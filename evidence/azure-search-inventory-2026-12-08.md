# Azure AI Search inventory — 8 December 2026

**Operator-reported result: no Azure AI Search services in the active enabled
subscription.** The following read-only Azure CLI command completed with `[]`:

```bash
az resource list \\
  --resource-type Microsoft.Search/searchServices \\
  --query "[].{Name:name,ResourceGroup:resourceGroup,Region:location}" \\
  -o json
```

```json
[]
```

The preceding `az account show` reported an enabled subscription. This record
contains only the scoped result supplied by the operator; it is not an
independently executed Azure check or a billing export. No credentials, account
identifiers, resource URLs or raw terminal transcript are published.

## Interpretation and scope

- No Search service was present in the queried subscription at observation time,
  so there is no remaining service there to incur ongoing Search capacity charges.
- The query does not cover other subscriptions, prove when Search was removed,
  or exclude historical charges that can appear later in billing.
- It does not establish that the resource group or other lab resources were
  deleted, or that total Azure spend is zero.
- No resource deletion, deployment or model evaluation was performed. Other
  resources, including shared model deployments, are retained; the owner
  requested no unnecessary deletion. Their costs remain unverified.
