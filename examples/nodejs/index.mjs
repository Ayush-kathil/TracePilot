import { metrics, trace } from "@opentelemetry/api";
import { logs, SeverityNumber } from "@opentelemetry/api-logs";
import { OTLPLogExporter } from "@opentelemetry/exporter-logs-otlp-proto";
import { OTLPMetricExporter } from "@opentelemetry/exporter-metrics-otlp-proto";
import { OTLPTraceExporter } from "@opentelemetry/exporter-trace-otlp-proto";
import { resourceFromAttributes } from "@opentelemetry/resources";
import { BatchLogRecordProcessor } from "@opentelemetry/sdk-logs";
import { PeriodicExportingMetricReader } from "@opentelemetry/sdk-metrics";
import { NodeSDK } from "@opentelemetry/sdk-node";
import { ATTR_SERVICE_NAME } from "@opentelemetry/semantic-conventions";

const endpoint = (process.env.TRACEPILOT_ENDPOINT || "http://localhost:8000").replace(/\/$/, "");
const ingestKey = process.env.TRACEPILOT_INGEST_KEY;
if (!ingestKey) {
  throw new Error("TRACEPILOT_INGEST_KEY is required");
}

const headers = { Authorization: `Bearer ${ingestKey}` };

const sdk = new NodeSDK({
  resource: resourceFromAttributes({
    [ATTR_SERVICE_NAME]: process.env.OTEL_SERVICE_NAME || "orders-nodejs",
    "deployment.environment": process.env.OTEL_ENVIRONMENT || "production",
  }),
  traceExporter: new OTLPTraceExporter({ url: `${endpoint}/v1/traces`, headers }),
  metricReader: new PeriodicExportingMetricReader({
    exporter: new OTLPMetricExporter({ url: `${endpoint}/v1/metrics`, headers }),
    exportIntervalMillis: 5000,
  }),
  logRecordProcessor: new BatchLogRecordProcessor(
    new OTLPLogExporter({ url: `${endpoint}/v1/logs`, headers })
  ),
});

sdk.start();

const tracer = trace.getTracer("orders-nodejs");
const meter = metrics.getMeter("orders-nodejs");
const counter = meter.createCounter("http_requests_total");
const logger = logs.getLogger("orders-nodejs");

await tracer.startActiveSpan("create_order", async (span) => {
  counter.add(1, { route: "/orders" });
  logger.emit({
    severityNumber: SeverityNumber.INFO,
    severityText: "INFO",
    body: "Order created via Node.js OTLP SDK",
  });
  span.end();
});

await sdk.shutdown();
