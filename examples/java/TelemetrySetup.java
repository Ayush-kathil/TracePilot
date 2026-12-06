import io.opentelemetry.api.common.Attributes;
import io.opentelemetry.api.logs.Severity;
import io.opentelemetry.api.metrics.LongCounter;
import io.opentelemetry.api.trace.Span;
import io.opentelemetry.exporter.otlp.http.logs.OtlpHttpLogRecordExporter;
import io.opentelemetry.exporter.otlp.http.metrics.OtlpHttpMetricExporter;
import io.opentelemetry.exporter.otlp.http.trace.OtlpHttpSpanExporter;
import io.opentelemetry.sdk.OpenTelemetrySdk;
import io.opentelemetry.sdk.logs.SdkLoggerProvider;
import io.opentelemetry.sdk.logs.export.BatchLogRecordProcessor;
import io.opentelemetry.sdk.metrics.SdkMeterProvider;
import io.opentelemetry.sdk.metrics.export.PeriodicMetricReader;
import io.opentelemetry.sdk.resources.Resource;
import io.opentelemetry.sdk.trace.SdkTracerProvider;
import io.opentelemetry.sdk.trace.export.BatchSpanProcessor;
import java.time.Duration;

public class TelemetrySetup {
  public static void main(String[] args) {
    String endpoint = System.getenv().getOrDefault("TRACEPILOT_ENDPOINT", "http://localhost:8000");
    String ingestKey = System.getenv("TRACEPILOT_INGEST_KEY");
    String authHeader = "Bearer " + ingestKey;

    Resource resource = Resource.getDefault().toBuilder()
        .put("service.name", "payments-java")
        .put("deployment.environment", "production")
        .build();

    SdkTracerProvider tracerProvider = SdkTracerProvider.builder()
        .setResource(resource)
        .addSpanProcessor(BatchSpanProcessor.builder(
            OtlpHttpSpanExporter.builder()
                .setEndpoint(endpoint + "/v1/traces")
                .addHeader("Authorization", authHeader)
                .build())
            .build())
        .build();

    SdkMeterProvider meterProvider = SdkMeterProvider.builder()
        .setResource(resource)
        .registerMetricReader(PeriodicMetricReader.builder(
            OtlpHttpMetricExporter.builder()
                .setEndpoint(endpoint + "/v1/metrics")
                .addHeader("Authorization", authHeader)
                .build())
            .setInterval(Duration.ofSeconds(5))
            .build())
        .build();

    SdkLoggerProvider loggerProvider = SdkLoggerProvider.builder()
        .setResource(resource)
        .addLogRecordProcessor(BatchLogRecordProcessor.builder(
            OtlpHttpLogRecordExporter.builder()
                .setEndpoint(endpoint + "/v1/logs")
                .addHeader("Authorization", authHeader)
                .build())
            .build())
        .build();

    OpenTelemetrySdk sdk = OpenTelemetrySdk.builder()
        .setTracerProvider(tracerProvider)
        .setMeterProvider(meterProvider)
        .setLoggerProvider(loggerProvider)
        .build();

    Span span = sdk.getTracer("payments-java").spanBuilder("authorize_payment").startSpan();
    LongCounter counter = sdk.getMeter("payments-java").counterBuilder("http_requests_total").build();
    counter.add(1);
    sdk.getSdkLoggerProvider().get("payments-java").logRecordBuilder()
        .setSeverity(Severity.INFO)
        .setBody("Payment authorized via Java OTLP SDK")
        .emit();
    span.end();

    tracerProvider.close();
    meterProvider.close();
    loggerProvider.close();
  }
}
