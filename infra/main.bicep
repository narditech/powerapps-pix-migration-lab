// The two payment functions on Azure: one database, two function apps.
//
//   az group create -n rg-pix-functions -l <region>
//   az deployment group create -g rg-pix-functions -f infra/main.bicep \
//     -p sqlLocation=<region that accepts Azure SQL in your subscription>
//
// Then package and deploy the code: see infra/README.md.
//
// There is no password anywhere. Both apps sign in to Azure SQL, to their
// storage and to nothing else with one managed identity.
//
// Honest limits: that identity is the administrator of the SQL server, so the
// demo can create its own tables. In production it would be a database user
// allowed to read and write three tables. No VNet or private endpoints, and
// callers use a function key where the connector definition asks for OAuth.

@description('Region for the function apps (Flex Consumption)')
param location string = resourceGroup().location

@description('Region for Azure SQL. Some subscriptions accept it in few regions.')
param sqlLocation string = location

@description('Short prefix for resource names')
param prefix string = 'pixfn'

var suffix = uniqueString(resourceGroup().id)
var apps = [
  { language: 'python', runtime: 'python', version: '3.12' }
  { language: 'csharp', runtime: 'dotnet-isolated', version: '10.0' }
]

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${prefix}-identity'
  location: location
}

// --- Azure SQL: Microsoft Entra sign-in only, so no password exists -----------
resource sqlServer 'Microsoft.Sql/servers@2023-08-01-preview' = {
  name: '${prefix}-sql-${suffix}'
  location: sqlLocation
  properties: {
    minimalTlsVersion: '1.2'
    publicNetworkAccess: 'Enabled' // lab only; production: private endpoint
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: identity.name
      sid: identity.properties.principalId
      tenantId: identity.properties.tenantId
      principalType: 'Application'
    }
  }
}

resource database 'Microsoft.Sql/servers/databases@2023-08-01-preview' = {
  parent: sqlServer
  name: 'pix'
  location: sqlLocation
  sku: { name: 'Basic', tier: 'Basic' }
}

// Lets Azure services (the function apps) reach the server (lab only).
resource sqlFirewallAzure 'Microsoft.Sql/servers/firewallRules@2023-08-01-preview' = {
  parent: sqlServer
  name: 'AllowAzureServices'
  properties: { startIpAddress: '0.0.0.0', endIpAddress: '0.0.0.0' }
}

// --- Storage: deployment packages and function keys ---------------------------
resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: '${prefix}${suffix}'
  location: location
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
  }
}

resource blobs 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: storage
  name: 'default'
}

resource packages 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [for app in apps: {
  parent: blobs
  name: 'package-${app.language}'
}]

resource blobOwner 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, identity.id, 'StorageBlobDataOwner')
  scope: storage
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    // Storage Blob Data Owner
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b')
  }
}

// --- Observability ------------------------------------------------------------
resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${prefix}-logs'
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${prefix}-insights'
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
  }
}

// --- One function app per language (Flex Consumption takes one app per plan) --
resource plans 'Microsoft.Web/serverfarms@2024-04-01' = [for app in apps: {
  name: '${prefix}-plan-${app.language}'
  location: location
  kind: 'functionapp'
  sku: { name: 'FC1', tier: 'FlexConsumption' }
  properties: { reserved: true }
}]

var sqlHost = 'tcp:${sqlServer.name}${environment().suffixes.sqlServerHostname},1433'
var sqlConnection = {
  python: 'Driver={ODBC Driver 18 for SQL Server};Server=${sqlHost};Database=pix;Authentication=ActiveDirectoryMsi;UID=${identity.properties.clientId};Encrypt=yes;'
  csharp: 'Server=${sqlHost};Database=pix;Authentication=Active Directory Managed Identity;User Id=${identity.properties.clientId};Encrypt=True;'
}

resource functions 'Microsoft.Web/sites@2024-04-01' = [for (app, i) in apps: {
  name: '${prefix}-${app.language}-${suffix}'
  location: location
  kind: 'functionapp,linux'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identity.id}': {} }
  }
  properties: {
    serverFarmId: plans[i].id
    httpsOnly: true
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}${packages[i].name}'
          authentication: {
            type: 'UserAssignedIdentity'
            userAssignedIdentityResourceId: identity.id
          }
        }
      }
      runtime: { name: app.runtime, version: app.version }
      scaleAndConcurrency: { instanceMemoryMB: 512, maximumInstanceCount: 40 }
    }
    siteConfig: {
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'AzureWebJobsStorage__clientId', value: identity.properties.clientId }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: insights.properties.ConnectionString }
        { name: 'SQL_CONNECTION', value: sqlConnection[app.language] }
        { name: 'DEMO_ENDPOINTS_ENABLED', value: '1' } // dev environment only
      ]
    }
  }
  dependsOn: [blobOwner, database, sqlFirewallAzure]
}]

output pythonApp string = functions[0].name
output csharpApp string = functions[1].name
