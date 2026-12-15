# Call / Dependency Graph (auto-generated)

Which module depends on which, from relative imports.
Arrows point from caller to the module it uses.

```mermaid
flowchart LR
    __init__ --> canonical
    __init__ --> dispute
    __init__ --> errors
    __init__ --> identity
    __init__ --> ledger
    __init__ --> mandate
    __init__ --> rails
    __init__ --> recorder
    __init__ --> sdk
    __init__ --> service
    __init__ --> states
    __init__ --> verifier
    api --> errors
    api --> service
    dispute --> errors
    identity --> errors
    ledger --> errors
    mandate --> canonical
    mandate --> errors
    mandate --> identity
    mcp_server --> errors
    mcp_server --> service
    rails --> errors
    rails --> ledger
    recorder --> canonical
    recorder --> identity
    sdk --> identity
    sdk --> service
    service --> canonical
    service --> dispute
    service --> errors
    service --> identity
    service --> ledger
    service --> mandate
    service --> rails
    service --> recorder
    service --> states
    service --> verifier
    states --> errors
    verifier --> canonical
    verifier --> errors
```

Reading guide: `sdk`, `api` and `mcp_server` are the three interfaces; all of them call `service`, which orchestrates `mandate`, `recorder`, `ledger`, `verifier`, `dispute` and `rails`. Leaf modules (`canonical`, `errors`, `states`) depend on nothing else in the package.
