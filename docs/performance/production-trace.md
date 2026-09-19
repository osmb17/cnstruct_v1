# Production cold-load trace

Status: preparation only. No production latency or bottleneck has been established.
Fly CLI access is required; do not infer production behavior from local timings.

## Server instrumentation

Set `CNSTRUCT_PERF_TRACE=1` for a diagnostic deployment. Logs prefixed
`cnstruct_perf` contain a worker boot ID, PID, machine ID, wall-clock timestamp,
request trace ID, inclusive wall/thread-CPU spans, cache hit status, and wire body
size. No job dimensions, credentials, images, or user identifiers are logged.
`Server-Timing` and `X-CNStruct-Trace` response headers correlate browser requests
with logs. Instrumentation is disabled by default; no response JSON changes.

The import timer starts when api.main imports the diagnostics module, not at
container launch. Matplotlib import and drawing-module import are separate spans;
font initialization is currently included in drawing imports. Use Python
`-X importtime` in a disposable matching container to attribute that further.
Thread CPU substantially below elapsed time is evidence of waiting, not proof
of throttling: compare Fly CPU metrics and concurrent request timelines.

ASGI arrival is not proxy arrival. Use Fly machine lifecycle logs and proxy
request correlation to account for the interval before Python receives a
request. Do not decode Fly request IDs into timestamps without a documented
clock contract. The interval outside `diagram_route` also includes dependency
execution, threadpool wait, serialization, and gzip; it is not a pure
serialization measurement. Rendering spans are inclusive, so do not sum child
spans with their parents. `_plan_base_img` includes cached access and decode;
`_find_dots` covers image analysis. `render_gallery` includes lock waiting.

## Reproduction protocol

1. Record deployed SHA, machine resources, worker PID/boot ID, startup timestamps,
   and font-cache state. Confirm the actual machine auto-stop configuration.
2. Use one signed-in browser and a fixed saved Classic G3 or Junction job. Capture
   a DevTools Performance recording (with screenshots) and Network log from job
   click through first visible diagram. Record diagram request count, request
   start, TTFB, response end, JSON processing, image decode, and first painted
   diagram frame. Screenshots establish visibility; image `load` alone does not.
3. Correlate request response headers with server spans and Fly logs. Do not
   export authorization headers or job contents into committed artifacts.
4. Repeat immediately with the same job. Distinguish frontend cache reuse,
   server cache hits, and a second worker's first render by trace/boot ID.
5. Repeat against a fresh local process and its immediately warm process using
   the same committed SHA, inputs, browser procedure, and font-cache state.
6. To measure genuinely cold production startup, coordinate a fresh diagnostic
   deployment or isolated matching machine. Do not stop serving production
   machines just to manufacture a cold request. A warmed health endpoint alone
   does not imply warmed renderer caches.

Remaining access-dependent work: deploy/enable instrumentation, capture machine
and proxy lifecycle, separate font startup and serialization where needed, and
record cold/warm production and browser paint totals. No optimization is justified
until these measurements identify the dominant cost.
