# T05.2 verification

## G1 shared reliability foundation — 4 December 2026

**Status.** The hardened offline candidate is ready for targeted independent review on `feature/agent-reliability-foundation`, based on accepted G0 checkpoint `e9006f8`. Decision Protocol v4 is selected. G1 acceptance and freezing the normalized diagnosis contract require independent review and real-provider evidence for the final candidate. [G0 verification](T05_1_VERIFICATION.md#g0-final-acceptance--4-december-2026)

### Independent review findings and resolution

| Finding | Reproduction and correction | Regression evidence |
| --- | --- | --- |
| P2 root identity | The prior collector dropped `targetRef.namespace`. A target in another namespace with the same name and UID passed `SeenIdentity`. The projection preserves the reference namespace and validation requires a matching explicit scope for direct identities and EndpointSlice targets. A namespaced Pod's ReplicaSet owner uses the Pod scope. Named Deployment, Service, ConfigMap and Service probe reads check the returned name and namespace. | Collector fixtures exercise foreign, absent and matching target namespaces. A wrong-name Service lookup yields an empty forbidden observation. The independent verifier checks the same root-identity boundary. |
| P2 evidence and request provenance | Changing the observed Pod UID across the observation and later request projections, or removing `assertions` under the same schema name, previously survived re-sealing of the journal. G1 rebuilds the exact exposed mapping and checks the admitted name, namespace and UID against collected identity, including named Pod details, logs and direct Pod probes. The full request configuration is pinned per profile and prompt, including the strict schema or JSON-object format. | Writer-based mutations change the binding, each of the three results, the unchanged-name schema, probe operation counts, correction feedback and asserted values. The checks reject the altered journals with recomputed digests. |
| P2 end-to-end verification | Three saved writer journals reproduced `KeyError: namespace` on historical retrieval, GPT-OSS-only profile rejection for Qwen, and diagnosis-only rejection for `Abstain`. The verifier now uses the original observation for history scope and timestamps, checks the selected profile, and binds `Abstain` to an `Inconclusive / ModelAbstained` result. | All three saved pilot journals pass. Both model profiles also produce accepted current v4 journals with history and with abstention. The separate historical G0 S01 verifier retains its live diagnosis, evidence and controller requirements. |
| P3 normalized diagnosis | The original projector accepted version 999, an empty digest and different started/recorded counts. The local projection now requires result schema 1, `Diagnosed / ModelFinalized`, a complete trace, nonzero identities, a canonical SHA-256 string, valid diagnosis fields and consistent counters within bounds. | Local tests reject each invalid condition. Independent admission rejects experimental pilot and abstention receipts and recomputes the digest, terminal accounting, evidence visibility, identity and typed grounding for a supported G1 diagnosis. |

The earlier duplicate-projection finding remains covered. Reopening an immutable historical projection can reproduce a view ID. A copy with conflicting observation and call provenance, source, times, namespace, scope, status or rows cannot establish a typed fact.

### Implemented shared contracts

| Requirement | Implemented and verified offline |
| --- | --- |
| Typed facts and query completeness | An assertion identifies an exposed view, zero-based exposed row, exact kind/namespace/name/UID and an allowlisted typed field. Coverage includes Deployment desired, actual, ready and available counts, the Service `app` selector, per-slice endpoint count, verified Pod phase, returned probe HTTP status, and parsed ConfigMap timeout. An exact exposed value can ground a fact from a partial response. Null counters remain unknown. Projection omission, collection limits, cursors, unavailability and named lookup absence carry distinct meaning. |
| Normalization and attribution | EndpointSlice `endpointsWereNil` distinguishes a nil API list normalized to zero from an explicit empty list. The count includes all entries in the named slice. Service `appSelector` and `selectorKeyCount` establish only this key's presence or absence in the selector of the observed object. A present null selector value is an incomplete response. The ConfigMap timeout is a parsed permitted value within its numeric bounds. HTTP status requires the matching probe subject and business or health path. Probe body failure can coexist with observed headers. Event and log identities retain their source scope and existing collection limits. No complete inventory or routing conclusion follows from an isolated value, page or failed read. |
| Whole decisions and bounded correction | The shared runtime checks transport and schema, intent/payload, resource identity, session bindings, typed assertions and admission before executing a whole batch. A rejected package admits zero tools. Corrective feedback uses bounded field and reference diagnostics. G0 recognized generation recovery remains in use with the original correction and resource budgets. Offline provider fixtures exercise a GPT-OSS generation rejection and a Qwen truncated completion followed by correction, as well as invalid handle and assertion corrections. |
| Narrow Pod handles | The isolated prototype derives handles from exposed ownership-verified Pod rows. It binds the original proposal to the request index, source view/row, namespace, Pod name and UID. Same-name replacements never acquire the old handle. Get, logs and direct probes recheck live identity before follow-on access. Both offline profiles exercise the binding and stale-resolution checks. B1/C1 can share the supported v4 contract using verified explicit Pod bindings while handle benefit remains unmeasured. |
| Supported execution path | Both in-cluster and external-reader invocation of `investigate <model>` use a sole v4 `decision` object with the G1 `assertions` field. Only Finalize can carry nonempty assertions. GPT-OSS uses strict JSON Schema and Qwen uses JSON object mode with the same local validator. `provider-smoke` uses that provider configuration. The journal records v4's existing discriminator `protocolVersion: 1` plus `foundationVersion: 1`, prompt 10 and the handle-pilot flag. Production has no handle prompt or mapping. |
| Independent verification | The verifier reconstructs ordered tool admission and execution, original views and history, handle resolution, observation binding, candidate and assertion validity, final status and usage accounting. It pins the whole provider configuration against the reviewed request shape for each profile. The v4 G0 verifier remains the entry point for historical S01. Reviewed G1 flat-pilot artifacts retain read-only verifier support under their previous journal discriminator. |

The field list reuses sanitized T04 projections. A contradiction across different reads keeps its original views and times. The independent checker and the runtime validate explicit assertions against the chosen view, and arbitrary causal prose remains subject to independent semantic assessment. Assertions can be empty, including for baseline diagnoses whose unsupported claims are measured during evaluation. No deterministic rule selects diagnostic reads or a root cause. [Architecture §§4–8](ARCHITECTURE.md#4-investigation-loop-and-decision-protocol) · [LLM strategy §§4–8](LLM_STRATEGY.md#4-model-interaction-and-prompting-strategy)

### Normalized diagnosis trust boundary

The local C# projection reads result shape. The supported downstream admission function is `verified_normalized_diagnosis(raw, incident, result)` in the independent verifier. It requires journal version 2 from the supported G1 investigation profile, the matching incident and terminal result, and a verified diagnosed outcome. It emits the versioned entity, category and mechanism together with session ID, incident ID and trace digest. G0, earlier G1 journals and experimental handle runs remain outside normalized admission. A future consumer must receive the admitted projection with its provenance from the authorized artifact path. A caller-supplied result or a well-formed digest alone supplies no admission.

Verification establishes internal consistency and grounding of explicit typed assertions within the recorded views. The digest checks the journal bytes, which rely on trusted custody for authenticity. Provider response text and raw cluster data are intentionally outside the exported evidence, so a coherent forged record cannot be distinguished cryptographically. Partial results, abstention and technical termination supply no diagnosis admission. The normalized shape remains a candidate contract. Its authenticated handoff to a future planner and the planner transport are downstream dependencies.

### Controlled protocol screening

Twelve single-attempt requests were sent outside Kubernetes. Three archived contexts represented no evidence, a decisive scale setting with a failed API item probe, and a readiness trajectory with workload and endpoint inventory. Each context was paired across both model profiles and two arms. Arm order alternated. The exact user message, medium reasoning, paid 12,000/2,000 per-request limits and 60,000/16,000 aggregate limits were held fixed. No typed assertion or handle extension was in this comparison. The production constructor reproduced both GPT-OSS v4 G0 bodies byte for byte. GPT-OSS strict schema compactness came from a closed flat object with one set of decision fields and no repeated intent branches. Intent compatibility continued to be enforced locally. Qwen retained JSON object mode. [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs)

| Context | GPT-OSS v4 | GPT-OSS compact | Qwen v4 | Qwen compact |
| --- | --- | --- | --- | --- |
| No evidence | Investigate admitted | ToolArguments | Investigate admitted | Investigate admitted |
| Scale evidence | Finalize admitted | Investigate admitted | DecisionSchemaMismatch | Finalize admitted |
| Readiness context | HTTP 400, invalid generation with extra root fields | HTTP 400, rejected root type | DecisionSchemaMismatch | DecisionSchemaMismatch |

Both admitted diagnoses identified the expected component and underlying cause on the scale context. Neither supplied fully grounded claims. GPT-OSS v4 inferred a complete Pod inventory from desired replica count. Qwen compact inferred zero endpoints, treated null replica counters as known zero, and drew broader routing and health conclusions than the shown selector, workload and probe supported. Tool proposals were not executed. The screening did not measure complete autonomous trajectories or correction success.

| Profile and arm | Admitted | Sum of estimated input | Reported input / completion / reasoning |
| --- | ---: | ---: | ---: |
| GPT-OSS v4 | 2/3 | 12,152 | 5,063 / 1,695 / 1,297 |
| GPT-OSS compact | 1/3 | 11,234 | 4,623 / 973 / 768 |
| Qwen v4 | 1/3 | 9,243 | 5,206 / 1,952 / 1,456 |
| Qwen compact | 2/3 | 9,176 | 5,182 / 3,020 / 1,873 |

Each GPT-OSS arm has one HTTP 400 without measured usage. Reservations remain separate. The compact arm saved 306 estimated input tokens per GPT-OSS request and 22–23 for Qwen. Compared request bodies shrank by 918 and 45 bytes respectively. Provider timing and cache observations are preserved. GPT-OSS v4 reported cached input on two replies and the other arms did not report cache usage. Different generated intents, missing usage, cache observations and the small sample limit efficiency and reliability conclusions. Both arms admitted 3/6. **Retain v4.** There is no material reliability improvement supporting a protocol switch. Owner-only contexts, source snapshots, driver, all responses, usage and request IDs are under `~/.local/state/kube-incident-agent/t05-g1-matched-e9006f8/`. The remaining authorization was unused.

### Offline acceptance record

- An isolated before-change .NET build reproduced the cross-namespace root and permissive result projector. The before-change Python counterexample accepted both digest-resealed provenance mutations and rejected the three original valid held-out journals. The amended verifier reverses those results. The preserved G0 S01 receipt and original controller lifecycle pass the historical verifier.
- The pinned .NET test image runs with `--network none` and a read-only root. Reader and investigation contracts cover the actual Kubernetes typed-client projections with incomplete, conflicting, omitted, unavailable, previously unseen and normalized data, stale Pod identity, bounded rejection/correction, and supported execution with both profile fixtures. The historical writer export also covers G0 bounded provider recovery and the original free-profile limit.
- The independent checker accepted all six G1 writer journals, one handle trajectory, one supported history/finalization trajectory and one supported abstention per model. It rejected 39 altered journals after their digests were recomputed. The acceptance command is `python3 tests/test_foundation_trace.py --writer-fixtures` with that writer output on stdin. The standalone verifier accepts artifacts through `python3 tests/verify_first_investigation.py --foundation-journal JOURNAL INCIDENT RESULT`.
- The complete local quality gate passed shell syntax, Python compilation and all 88 discovered regressions, `git diff --check`, the Docker workload contracts (230 assertions), local workload and agent image builds, the historical and G1 writer checks, and base, storage, reader and investigator Kustomize rendering with kubectl v1.36.1. The reader RBAC and rendered investigator image reference are checked against the generated workload configuration. The Docker test image ID of that increment is `sha256:c7558819f3609423a81e2129ee5ed3ad98f7fafca800e0d3a14ab5218e594754` and the release image ID is `sha256:f1d14c8db12c1355cc9f4d785bdb35c8acde18aee8d132083c873086ce8de5fc`. The GitHub workflow has no run for these uncommitted changes.

### Verification hardening follow-up

| Finding | Confirmed defect and enforced invariant | Regression evidence |
| --- | --- | --- |
| P2 event admission | A visible Pod UID with unresolved ownership previously passed the verifier. Admission now requires both prior exposure and prior registration in the same session. The version 2 evidence journal records new UID/name bindings with the originating collection after runtime ownership checks. Repeated verification is idempotent and a UID cannot rebind. A batch cannot depend on a registration made during that batch. Historical retrieval cannot register a subject. | Both profiles reject a mixed batch containing an unresolved subject before either tool runs, then admit a corrected batch with a registered subject. Mutations substitute the unresolved subject, forge a registration on its collection or on a history read, and place a Kubernetes Event outside the query time window. |
| P2 temporal integrity | Replacing a collection's start and end with post-terminal times previously survived consistent edits of the observation, execution, request projections, and digest. Live and historical executions now have to fit in the session window and follow the previous execution. Version 2 additionally times requests, responses, batch admission, rejections and terminal decisions. Evidence must complete before dispatch of any request exposing it. History keeps the original evidence time and records its own execution time. | Writer-based mutations test a future collection, future history execution and a request timestamp before the evidence it uses. A boundary test preserves all seven fractional timestamp digits. |
| P3 counter types | JSON floats, including integral values, previously compared equal to replayed integer counts and entered normalization. The result and terminal event now require bounded JSON integers that match replayed accounting. The external result must also match the terminal record by JSON type and value. Budget and iteration fields are checked on the same basis. | The mutated receipts exercise decimal, string and boolean counters, a negative count and a non-integer recorded budget. Diagnosed mutations are also tested through normalized admission. |

The registration ledger is separate from the prompt. A verified registration may precede a later failed log or probe step, or a collection limit that omits its row. The verifier checks that the origin could register that exact subject and that exposed ownership does not contradict the registration. Older G1 artifacts can establish registration from retained verified Pod provenance. Earlier artifacts cannot prove registration of a hidden subject whose proof was never retained. The historical G0 verifier keeps its original contract. Version 2 adds journal evidence and does not change Decision Protocol v4, the prompts, or investigation budgets. UTC clock regressions can invalidate causal time checks. A digest and a structurally consistent ledger still depend on trusted artifact custody.

The previous test-image ID above is corrected against Docker build and inspection evidence. The hardening candidate uses the following immutable local identities:

| Artifact | Verified identity |
| --- | --- |
| Replay driver and test image | `sha256:22bdaad080fda570fe4ccaacd4f88285a5b8be2d3664402a7f3ec60afd6ee065` |
| Release image | `sha256:93006fbfdc71f4144938335edd0b8bec0d3d94ab88cdb2d550f7998d5b1ae24d` |
| `Reader.dll` in both images | `eaa973d6851d213f3e3045bf4167e6250e5b73218f74101549db4be8e868ce58` |

The local gate passed `python3 -m compileall`, all 91 discovered Python tests, shell syntax and whitespace checks, and builds of both pinned agent images. The read-only, network-disabled .NET image passed the reader and investigation contracts, including the G0 writer and its independent verifier. The G1 writer produced 14 accepted journals and the checker rejected 272 digest-resealed mutations. Both profiles cover historical retrieval, finalization, abstention, provider HTTP failure, completion overrun, correction exhaustion and cancellation. The earlier G1 writer fixtures, three archived review journals and the original G0 S01/controller artifacts also pass. All four replay rehearsals passed the candidate image and snapshot checks. Each diagnosis took two stubbed provider attempts and each abstention took one. The documented offline command block also produced four passing receipts. Five checks rejected mismatched assembly, replay input, model, execution mode and acceptance case. Workload builds and 230 workload contract assertions were reused with the same workload source ID. Kustomize rendering, reader RBAC and the investigator image reference were rechecked with kubectl v1.36.1. The local gate used no provider inference or Kubernetes mutations.

### Registration and normalized admission follow-up

The prior verifier let a rowless log lookup with `NotFound` register the UID and authorize an event read despite unresolved ownership. The .NET collector fixture confirms the stage distinction. An initial Pod 404 performs one Kubernetes request, returns `NotFound` and records an empty registration delta. A 404 from `pods/log` after the Pod, ReplicaSet and Deployment checks performs four requests, records the registered UID/name and returns `Partial` with an attribution failure row. Both profiles' writer fixtures carry the latter through a later `get_events` and a verified diagnosis. Digest-resealed mutations substitute pre-ownership Pod absence, a scope rejection or an exhausted lookup before ownership. The verifier rejects them at registration.

The independent checker binds retained proof to its source, identity and compatible observation outcome. If a valid exit omitted the proof row, the checker requires a compatible failure or storage limit and enough counted operations to reach ownership verification. A claimed operation-limit exit requires actual exhaustion of the session budget. Probes and logs may reach their local scope check after verification. An earlier failure cannot authorize a subject solely from a registration delta. A cancelled collection cannot be followed by another admission or a diagnosed result.

Removing version metadata, v2 timestamps and registration deltas from a previously accepted diagnosis let the legacy verifier path supply normalized admission for both profiles. Normalized admission now requires the exact integer journal version 2 before running full verification. The archive entry point still accepts eligible historical records. The regression test demonstrates that a resealed downgrade can pass archival verification while failing normalized admission. Substituted version values and removed v2 timestamps or deltas are rejected.

The affected offline gate passed Python compilation, all 93 Python tests, network-disabled .NET reader and investigation contracts, and the G0 writer and archived S01/controller verification. The independent checker accepted 14 G1 writer journals and rejected 292 resealed mutations. Earlier G1 writer journals and the three archived review journals still verify via the archive path. Base, storage, reader and investigator Kustomize rendering, reader RBAC, shell syntax and whitespace checks passed. The previous workload builds and 230 workload assertions apply to the unchanged workload source ID. This follow-up changed the host verifier and test fixtures. The release image and its reader assembly were reused and their identities verified.

| Candidate artifact | Verified identity |
| --- | --- |
| Test and replay image | `sha256:84014b8c49edfdfef664b07094606652d921cfa6994a7654d873b37f7ae9144d` |
| Release image | `sha256:93006fbfdc71f4144938335edd0b8bec0d3d94ab88cdb2d550f7998d5b1ae24d` |

The documented offline command block was rerun with these IDs. Both profiles produced a verified diagnosis with a typed assertion in two stubbed attempts and a complete abstention in one. Each run exited zero. The checker matched the driver reader hash to the release assembly. Independent engineering review and authorized real-provider evidence remain pending.
| `Reader.dll` in both images | `eaa973d6851d213f3e3045bf4167e6250e5b73218f74101549db4be8e868ce58` |

### Pod registration request accounting

The verifier checked request counts when a registration had no retained proof row. A retained row could establish ownership without checking that the journal charged the requests needed to reach that stage. For both profiles, the prior checker admitted a `pods/log` 404 after its four Kubernetes requests were changed to zero, three or five. The reproductions also updated the remaining operation counts in subsequent prompts and recomputed the digest. The prior positive regression inherited one request from a pre-ownership Pod failure. The writer fixtures also simulated Pod ownership without charging its Kubernetes requests.

The version 2 verifier now reconciles registration proof with the tool, observation outcome, failure stage and counted operations. The named checks apply to retained proof for a new registration or a previously registered UID. The inventory check charges the page and the controller reads implied by both verified and unresolved members. A complete page, including a page whose only limitation is pagination, has an exact count. A partial page can involve omitted lookups, so the checker enforces the minimum justified by its retained rows and registrations. For rowless registrations it retains the stage, scope and exhaustion requirements and caps named counts at the last possible request.

| Retained stage or outcome | Kubernetes accounting |
| --- | --- |
| Named Pod before ownership | The initial Pod request is followed by the ReplicaSet and Deployment requests as each stage is reached. A failure at either controller can occur before registration. |
| Completed ownership, Pod projection or missing local Pod/container data | Three requests establish the Pod, its ReplicaSet and its Deployment. Local checks add zero requests. |
| Log collection and post-log Pod check | Dispatch to `pods/log` adds a fourth request. The subsequent Pod check adds a fifth. A response such as a log 404 proves dispatch. A timeout may happen before or after either dispatch. |
| Direct Pod probe | Three Kubernetes requests establish ownership. A dispatched HTTP probe is charged separately. |

The writer trajectories for both profiles now use the production collector and generated Kubernetes client over offline HTTP stubs. The SDK boundary fixture confirms that an already-cancelled call can stop before it is charged. A separate collector test confirms the charge when cancellation follows dispatch. The existing typed-client tests cover both controller lookup failures and the three, four and five request log stages. Re-sealed regressions cover inventory, named Pod reads, logs and probes. Earlier synthetic v2 receipts with missing registration costs fail the corrected checks and are superseded by the new writer output. The accepted G0 S01/controller artifact and earlier G1 archive format remain verifiable through their existing paths. Normalized admission still requires journal version 2.

The affected offline gate passed Python compilation, all 95 Python tests, network-disabled .NET contracts, both writer checks, and 306 digest-resealed mutation checks against 14 accepted G1 journals. Kustomize rendering, reader RBAC, shell syntax and whitespace checks passed. The previous workload builds and 230 workload assertions apply to the unchanged workload source ID. This follow-up changed the host verifier and test fixtures. It reused the release image and confirmed that the replay driver's `Reader.dll` matches it.

| Candidate artifact | Verified identity |
| --- | --- |
| Test and replay image | `sha256:ef7ff2ea0360f715bdd5e6a40ad0cf135ea79c20f20f59cae52caf28908ff1b9` |
| Release image | `sha256:93006fbfdc71f4144938335edd0b8bec0d3d94ab88cdb2d550f7998d5b1ae24d` |
| `Reader.dll` in both images | `eaa973d6851d213f3e3045bf4167e6250e5b73218f74101549db4be8e868ce58` |

The documented offline block passed for all four trajectories on these identities. GPT-OSS and Qwen each produced a verified diagnosis and a separate verified abstention. Each run exited zero. Targeted independent review and authorized real-provider verification remain pending.

### Minimum real-provider continuation

The replay driver runs `InvestigationCli.Investigate` from the exact release reader assembly. Only the evidence source and, in `offline` mode, the provider transport are substituted. The diagnosis replay uses a frozen set of sanitized workload, Deployment, Service, EndpointSlice or ConfigMap snapshots. Unlisted requests return explicit `Unavailable` and history uses the runtime archive. The driver schedules no tools. The public fixtures in `tests/fixtures/g1-replay/` rehearse the procedure. For the real check, freeze and independently inspect one held-out evidence-bearing file and one no-evidence file in the same format, with identical bytes per case across providers. Use ordinary compact retained rows and omit scenario labels, expected causes and other evaluator data from the inputs.

Use the reviewed immutable images, schema grounding v1 and prompt 10, medium reasoning, and the same budgets for each case across profiles. The diagnosis case uses the paid 12,000-input profile and the abstention case uses the free 4,500-input profile. Both use a 2,000-token completion cap, 60,000 input and 16,000 output in aggregate, 12 iterations, 16 physical attempts, 20 tool calls, 60 operations, and 180/45 second session and request limits. The driver prints the replay input and reader assembly hashes, incident, result and complete JSONL journal as a receipt. The verifier binds the receipt to the pinned release assembly, selected model, input bytes, expected profile and original replay rows.

After targeted independent review and explicit authorization for provider use, set `G1_REPLAY_DIR` to an owner-only directory with the two frozen inputs and `G1_GROQ_KEY_FILE` to an existing authorized credential readable by the driver's UID 1654. Keep credentials outside the evidence directory. Substitute reviewed image IDs below if a subsequent reviewed build supersedes this candidate. This block records a separate receipt, exit code and stderr for each run.

```bash
set -euo pipefail
umask 077
: "${G1_REPLAY_DIR:?Set the frozen replay directory}"
: "${G1_GROQ_KEY_FILE:?Set the authorized credential path}"
test_image=sha256:ef7ff2ea0360f715bdd5e6a40ad0cf135ea79c20f20f59cae52caf28908ff1b9
release_image=sha256:93006fbfdc71f4144938335edd0b8bec0d3d94ab88cdb2d550f7998d5b1ae24d
receipts=$(mktemp -d "$G1_REPLAY_DIR/receipts.XXXXXX")
reader_hash=$(docker run --pull=never --rm --network none --read-only \
  --entrypoint sha256sum "$release_image" /app/Reader.dll)
reader_hash=${reader_hash%% *}
printf '%s\n' "$test_image" "$release_image" "$reader_hash" > "$receipts/images.txt"
git rev-parse HEAD > "$receipts/source-revision.txt"
git status --porcelain > "$receipts/source-status.txt"
sha256sum "$G1_REPLAY_DIR"/{diagnosis,abstain}.json > "$receipts/inputs.sha256"

gate_failed=0
for model in openai/gpt-oss-120b qwen/qwen3.8-27b; do
  for case in diagnosis abstain; do
    input=$G1_REPLAY_DIR/$case.json
    base=$receipts/${model##*/}-$case
    exit_code=0
    docker run --pull=never --rm --read-only --tmpfs /tmp:rw,noexec,nosuid,size=16m -i \
      --mount "type=bind,src=$G1_GROQ_KEY_FILE,dst=/run/groq/key,readonly" \
      "$test_image" --provider-replay "$model" authorized-provider \
      < "$input" > "$base.json" 2> "$base.stderr" || exit_code=$?
    printf '%s\n' "$exit_code" > "$base.exit"
    python3 tests/verify_g1_replay.py --model "$model" --mode authorized-provider \
      --case "$case" --input "$input" --reader-sha256 "$reader_hash" \
      < "$base.json" > "$base.verification" 2>&1 || gate_failed=1
    if test "$exit_code" != 0; then gate_failed=1; fi
  done
done
test "$gate_failed" = 0
```

For offline rehearsal, use the public fixtures, remove the credential mount, add `--network none` and select `offline` in both commands. The final gate executes that variant for all four trajectories. Use `--foundation-journal JOURNAL INCIDENT RESULT` for direct checking of the decoded journal, including technical terminations that do not satisfy the acceptance cases.

Require one model-selected `Investigate` followed by a `Finalize` with at least one independently matching typed assertion, plus a separate complete `Abstain` per profile. Retain all attempts, request and model identifiers, token reservations and usage, quota, latency and any correction, schema failure or incompatible result. Independently assess causal claims against the actual exposed views. The procedure assesses compatibility using bounded snapshots. Live Kubernetes behavior, treatment effectiveness and handle benefits require separate evidence. The additional schema and context still consume the existing budgets, and representative GPT-OSS histories can exceed the free context cap. Independent engineering review and real-provider evidence remain required before G1 acceptance and contract freeze. [Architecture §§16–17](ARCHITECTURE.md#16-incremental-implementation-and-acceptance)
