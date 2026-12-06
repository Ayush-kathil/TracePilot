package main

import (
	"context"
	"os"
	"strings"

	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/exporters/otlp/otlplog/otlploghttp"
	"go.opentelemetry.io/otel/exporters/otlp/otlpmetric/otlpmetrichttp"
	"go.opentelemetry.io/otel/exporters/otlp/otlptrace/otlptracehttp"
	otellog "go.opentelemetry.io/otel/log"
	sdklog "go.opentelemetry.io/otel/sdk/log"
	sdkmetric "go.opentelemetry.io/otel/sdk/metric"
	"go.opentelemetry.io/otel/sdk/resource"
	sdktrace "go.opentelemetry.io/otel/sdk/trace"
	semconv "go.opentelemetry.io/otel/semconv/v1.26.0"
)

func main() {
	ctx := context.Background()
	endpoint := strings.TrimPrefix(strings.TrimPrefix(os.Getenv("TRACEPILOT_ENDPOINT"), "https://"), "http://")
	if endpoint == "" {
		endpoint = "localhost:8000"
	}
	headers := map[string]string{"Authorization": "Bearer " + os.Getenv("TRACEPILOT_INGEST_KEY")}

	res, _ := resource.New(ctx, resource.WithAttributes(
		semconv.ServiceName("inventory-go"),
		semconv.DeploymentEnvironmentName("production"),
	))

	traceExp, _ := otlptracehttp.New(ctx, otlptracehttp.WithEndpoint(endpoint), otlptracehttp.WithInsecure(), otlptracehttp.WithHeaders(headers))
	tp := sdktrace.NewTracerProvider(sdktrace.WithBatcher(traceExp), sdktrace.WithResource(res))
	otel.SetTracerProvider(tp)
	defer tp.Shutdown(ctx)

	metricExp, _ := otlpmetrichttp.New(ctx, otlpmetrichttp.WithEndpoint(endpoint), otlpmetrichttp.WithInsecure(), otlpmetrichttp.WithHeaders(headers))
	mp := sdkmetric.NewMeterProvider(sdkmetric.WithReader(sdkmetric.NewPeriodicReader(metricExp)), sdkmetric.WithResource(res))
	otel.SetMeterProvider(mp)
	defer mp.Shutdown(ctx)

	logExp, _ := otlploghttp.New(ctx, otlploghttp.WithEndpoint(endpoint), otlploghttp.WithInsecure(), otlploghttp.WithHeaders(headers))
	lp := sdklog.NewLoggerProvider(sdklog.WithProcessor(sdklog.NewBatchProcessor(logExp)), sdklog.WithResource(res))
	defer lp.Shutdown(ctx)

	_, span := otel.Tracer("inventory-go").Start(ctx, "check_stock")
	var rec otellog.Record
	rec.SetBody(otellog.StringValue("Stock checked via Go OTLP SDK"))
	lp.Logger("inventory-go").Emit(ctx, rec)
	span.End()
}
