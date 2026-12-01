targetScope = 'resourceGroup'
param applicationInsightsId string
param actionGroupId string
param applicationUrl string
@allowed(['staging', 'production'])
param environmentName string
param location string = resourceGroup().location

resource probe 'Microsoft.Insights/webtests@2022-06-15' = {
  name: 'telecom-${environmentName}-readiness'
  location: location
  tags: { 'hidden-link:${applicationInsightsId}': 'Resource' }
  properties: {
    Name: 'telecom-${environmentName}-readiness'
    SyntheticMonitorId: 'telecom-${environmentName}-readiness'
    Kind: 'standard'
    Enabled: true
    Frequency: 300
    Timeout: 30
    RetryEnabled: true
    Locations: [{ Id: 'emea-nl-ams-azr' }, { Id: 'us-ca-sjc-azr' }, { Id: 'apac-sg-sin-azr' }]
    Request: { RequestUrl: '${applicationUrl}/readyz', HttpVerb: 'GET' }
    ValidationRules: { ExpectedHttpStatusCode: 200, SSLCheck: true, SSLCertRemainingLifetimeCheck: 7 }
  }
}
resource alert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'telecom-${environmentName}-unavailable'
  location: 'global'
  properties: {
    description: 'Readiness failed from at least two external locations.'
    severity: 1
    enabled: true
    scopes: [probe.id, applicationInsightsId]
    evaluationFrequency: 'PT1M'
    windowSize: 'PT5M'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.WebtestLocationAvailabilityCriteria'
      webTestId: probe.id
      componentId: applicationInsightsId
      failedLocationCount: 2
    }
    actions: [{ actionGroupId: actionGroupId }]
  }
}
