targetScope = 'resourceGroup'

@allowed(['staging', 'production'])
param environmentName string
@description('Immutable middleware image in ACR; build telecom-middleware/Dockerfile.')
param image string
param revisionSuffix string
param registryServer string
param keyVaultName string
param jwksUrl string
param jwtIssuer string
param jwtAudience string
param claimNamespace string = 'https://telecom.example/'
param allowedServiceClientIds string
param mongodbDatabase string = 'telecom'
param location string = resourceGroup().location

// Deploy main.bicep first. Its identity already has AcrPull and Key Vault Secrets User.
resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'telecom-mcp-${environmentName}-id'
}
resource environment 'Microsoft.App/managedEnvironments@2024-03-01' existing = {
  name: 'telecom-mcp-${environmentName}-env'
}
resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}
resource middleware 'Microsoft.App/containerApps@2024-03-01' = {
  name: 'telecom-middleware-${environmentName}'
  location: location
  identity: { type: 'UserAssigned', userAssignedIdentities: { '${identity.id}': {} } }
  properties: {
    managedEnvironmentId: environment.id
    configuration: {
      activeRevisionsMode: 'Multiple'
      ingress: {
        external: false
        targetPort: 9000
        transport: 'auto'
        allowInsecure: false
        traffic: [{ latestRevision: true, weight: 100 }]
      }
      registries: [{ server: registryServer, identity: identity.id }]
      secrets: [{
        name: 'mongodb-uri'
        keyVaultUrl: '${vault.properties.vaultUri}secrets/telecom-middleware-mongodb-uri'
        identity: identity.id
      }]
    }
    template: {
      revisionSuffix: revisionSuffix
      containers: [{
        name: 'middleware'
        image: image
        resources: { cpu: json('0.5'), memory: '1Gi' }
        env: [
          { name: 'TELECOM_MW_ENV', value: environmentName }
          { name: 'TELECOM_MW_HTTP_HOST', value: '0.0.0.0' }
          { name: 'TELECOM_MW_STORE', value: 'mongodb' }
          { name: 'TELECOM_MW_MONGODB_URI', secretRef: 'mongodb-uri' }
          { name: 'TELECOM_MW_MONGODB_DATABASE', value: mongodbDatabase }
          { name: 'TELECOM_MW_IDENTITY_VERIFIER', value: 'jwks' }
          { name: 'TELECOM_MW_JWKS_URL', value: jwksUrl }
          { name: 'TELECOM_MW_JWT_ISSUER', value: jwtIssuer }
          { name: 'TELECOM_MW_JWT_AUDIENCE', value: jwtAudience }
          { name: 'TELECOM_MW_CLAIM_NAMESPACE', value: claimNamespace }
          { name: 'TELECOM_MW_SERVICE_AUTH', value: 'jwks' }
          { name: 'TELECOM_MW_SERVICE_ALLOWED_CLIENT_IDS', value: allowedServiceClientIds }
        ]
        probes: [
          { type: 'Liveness', httpGet: { path: '/healthz', port: 9000 }, periodSeconds: 30 }
          { type: 'Readiness', httpGet: { path: '/readyz', port: 9000 }, periodSeconds: 10 }
          { type: 'Startup', httpGet: { path: '/healthz', port: 9000 }, periodSeconds: 5, failureThreshold: 30 }
        ]
      }]
      scale: { minReplicas: 1, maxReplicas: 3 }
    }
  }
}
output backendBaseUrl string = 'https://${middleware.properties.configuration.ingress.fqdn}/api/v1'
