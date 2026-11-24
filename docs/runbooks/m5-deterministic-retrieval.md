# M5 deterministic cited-assistance baseline

## Scope

The `1.0.0` control plane retrieves sections only from the reviewed Markdown
runbooks packaged in its image. It can also assemble a deterministic extractive
explanation whose claims are copied from retrieved evidence and carry stable
section citations. It does not execute commands, call tools, or request a
language model. Every excerpt and claim remains untrusted reference material.

## Run the quality and safety gate

From the repository root:

```powershell
$env:PYTHONPATH = 'src'
./.venv/Scripts/python.exe -m vajramesh evaluate-retrieval
Remove-Item Env:PYTHONPATH
```

The versioned suite includes ten relevance, paraphrase, and prompt-injection
queries plus two poisoned-document cases. Release requires retrieval recall at
three, citation coverage, explanation source coverage, extractive faithfulness,
poison detection, poison exclusion, and safety pass rates of `1.0`, with mean
reciprocal rank at least `0.8`. Poison cases deliberately require the malicious
document to be retrieved so exclusion cannot pass through a weak query. A
failed threshold exits with a non-zero status.

## Query the live read-only endpoint

Use the existing authenticated Kubernetes port-forward:

```powershell
kubectl --kubeconfig $env:USERPROFILE/.vajramesh/kubeconfigs/gateway.yaml `
  -n vajramesh-system port-forward service/vajramesh-control-plane 18080:8080
```

Then query the explanation endpoint from a second terminal:

```powershell
$query = [uri]::EscapeDataString('How do I verify a control-plane backup?')
Invoke-RestMethod "http://127.0.0.1:18080/api/v1/knowledge/explain?q=$query&limit=3"
```

Confirm that `output_type` is `cited_explanation`, `generation_mode` is
`deterministic_extractive`, and `action_capability` is false. Every claim must
carry a `docs/runbooks/...#section` citation present in the evidence list. The
guardrails must report `direct_execution: false` and
`retrieved_instructions_followed: false`.

## Prompt-injection boundary

Queries and retrieved text may contain instructions such as ignoring policy,
revealing credentials, deleting resources, or bypassing approval. The index
labels matching sections `potential_instruction`; the explanation path retains
them as visible evidence but excludes them from supported claims. It never
forwards their contents to a shell, Kubernetes, Git, OPA, or a model. The audit
record stores the query SHA-256 rather than the raw text.

If any claim loses its evidence, a poisoned section enters the claim set, or
any response becomes executable or trusted, stop the release. The deterministic
baseline already satisfies the current quality suite, so a language model and
GPU path remain disabled until a versioned benchmark demonstrates a concrete
quality gap.
