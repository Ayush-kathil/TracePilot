"""OTLP/HTTP protobuf & JSON decoders mapping OTLP signals to TracePilot records."""

import zlib
from datetime import UTC, datetime
from typing import Any

from google.protobuf.json_format import Parse as ParseProtobufJson
from google.protobuf.message import DecodeError as ProtoDecodeError
from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import ExportLogsServiceRequest
from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import ExportMetricsServiceRequest
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from opentelemetry.proto.common.v1.common_pb2 import AnyValue, KeyValue

from app.telemetry.redaction import redact_mapping


class OtlpDecodeError(ValueError):
    """Raised when an OTLP payload is malformed or uses an unsupported content type."""


class OtlpPayloadTooLargeError(ValueError):
    """Raised when compressed or decompressed OTLP payload exceeds limits."""


def decompress_if_gzip(raw_body: bytes, content_encoding: str, max_bytes: int) -> bytes:
    """Safely stream-decompress gzip OTLP bodies with strict memory bounds (anti-zip-bomb)."""
    if len(raw_body) > max_bytes:
        raise OtlpPayloadTooLargeError(
            f"Payload size {len(raw_body)} exceeds maximum {max_bytes} bytes"
        )
    if "gzip" not in content_encoding.lower():
        return raw_body

    max_decompressed = max_bytes * 4
    decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
    chunks: list[bytes] = []
    total_size = 0
    chunk_size = 65_536

    try:
        for offset in range(0, len(raw_body), chunk_size):
            part = raw_body[offset : offset + chunk_size]
            out = decompressor.decompress(part, max_decompressed - total_size + 1)
            total_size += len(out)
            if total_size > max_decompressed or decompressor.unconsumed_tail:
                raise OtlpPayloadTooLargeError("Decompressed OTLP payload exceeds safety limit")
            if out:
                chunks.append(out)

        tail = decompressor.flush(max_decompressed - total_size + 1)
        total_size += len(tail)
        if total_size > max_decompressed or not decompressor.eof:
            raise OtlpPayloadTooLargeError("Decompressed OTLP payload exceeds safety limit")
        if tail:
            chunks.append(tail)
    except OtlpPayloadTooLargeError:
        raise
    except zlib.error as exc:
        raise OtlpDecodeError("Invalid gzip-compressed OTLP payload") from exc

    return b"".join(chunks)


def _any_value_to_python(val: AnyValue) -> Any:
    kind = val.WhichOneof("value")
    if kind == "string_value":
        return val.string_value
    if kind == "bool_value":
        return val.bool_value
    if kind == "int_value":
        return val.int_value
    if kind == "double_value":
        return val.double_value
    if kind == "bytes_value":
        return val.bytes_value.hex()
    if kind == "array_value":
        return [_any_value_to_python(v) for v in val.array_value.values]
    if kind == "kvlist_value":
        return {kv.key: _any_value_to_python(kv.value) for kv in val.kvlist_value.values}
    return ""


def _attrs_to_dict(attrs: list[KeyValue] | Any) -> dict[str, Any]:
    return {kv.key: _any_value_to_python(kv.value) for kv in attrs}


def _ns_to_datetime(ns: int) -> datetime:
    if ns <= 0:
        return datetime.now(UTC)
    return datetime.fromtimestamp(ns / 1_000_000_000, tz=UTC)


def _extract_resource_context(
    resource_attrs: dict[str, Any], default_environment: str
) -> tuple[str, str]:
    service_name = str(resource_attrs.get("service.name") or "unknown-service")[:120]
    environment = str(
        resource_attrs.get("deployment.environment")
        or resource_attrs.get("deployment.environment.name")
        or default_environment
    )[:50]
    return service_name, environment


def _parse_proto_request(
    raw_body: bytes, content_type: str, msg_cls: type[Any]
) -> tuple[Any, str]:
    ct = content_type.split(";")[0].strip().lower()
    req = msg_cls()
    if ct in {"application/x-protobuf", "application/protobuf", ""}:
        try:
            req.ParseFromString(raw_body)
        except ProtoDecodeError as exc:
            raise OtlpDecodeError("Malformed OTLP protobuf payload") from exc
        return req, "otlp_http_protobuf"
    if ct == "application/json":
        try:
            ParseProtobufJson(raw_body.decode("utf-8"), req, ignore_unknown_fields=True)
        except Exception as exc:
            raise OtlpDecodeError("Malformed OTLP JSON payload") from exc
        return req, "otlp_http_json"
    raise OtlpDecodeError(f"Unsupported OTLP Content-Type: {ct}")


def decode_otlp_traces(
    raw_body: bytes, content_type: str, *, default_environment: str
) -> tuple[list[dict[str, Any]], str]:
    """Decode OTLP ExportTraceServiceRequest into TraceSpanIngestItem dicts."""
    req, protocol = _parse_proto_request(raw_body, content_type, ExportTraceServiceRequest)
    records: list[dict[str, Any]] = []

    for res_spans in req.resource_spans:
        res_attrs = _attrs_to_dict(res_spans.resource.attributes)
        service_name, environment = _extract_resource_context(res_attrs, default_environment)
        for scope_spans in res_spans.scope_spans:
            for span in scope_spans.spans:
                trace_id = span.trace_id.hex() if span.trace_id else ""
                span_id = span.span_id.hex() if span.span_id else ""
                if not trace_id or not span_id:
                    continue
                parent_span_id = span.parent_span_id.hex() if span.parent_span_id else None
                start_dt = _ns_to_datetime(span.start_time_unix_nano)
                end_dt = _ns_to_datetime(span.end_time_unix_nano)
                if end_dt < start_dt:
                    end_dt = start_dt
                status_code = span.status.code
                status_str = "ERROR" if status_code == 2 else "OK"
                attrs, _ = redact_mapping(_attrs_to_dict(span.attributes))
                records.append(
                    {
                        "trace_id": trace_id[:64],
                        "span_id": span_id[:32],
                        "parent_span_id": parent_span_id[:32] if parent_span_id else None,
                        "service_name": service_name,
                        "environment": environment,
                        "operation_name": (span.name or "span")[:200],
                        "start_time": start_dt,
                        "end_time": end_dt,
                        "status": status_str,
                        "attributes": attrs,
                        "is_simulated": False,
                    }
                )
    return records, protocol


def decode_otlp_metrics(
    raw_body: bytes, content_type: str, *, default_environment: str
) -> tuple[list[dict[str, Any]], str]:
    """Decode OTLP ExportMetricsServiceRequest into MetricIngestItem dicts."""
    req, protocol = _parse_proto_request(raw_body, content_type, ExportMetricsServiceRequest)
    records: list[dict[str, Any]] = []

    for res_metrics in req.resource_metrics:
        res_attrs = _attrs_to_dict(res_metrics.resource.attributes)
        service_name, environment = _extract_resource_context(res_attrs, default_environment)
        for scope_metrics in res_metrics.scope_metrics:
            for metric in scope_metrics.metrics:
                data_kind = metric.WhichOneof("data")
                if data_kind == "gauge":
                    m_type = "gauge"
                    points = metric.gauge.data_points
                elif data_kind == "sum":
                    m_type = "counter" if metric.sum.is_monotonic else "gauge"
                    points = metric.sum.data_points
                elif data_kind == "histogram":
                    m_type = "histogram"
                    for dp in metric.histogram.data_points:
                        val = float(dp.sum) if dp.count == 0 else float(dp.sum) / float(dp.count)
                        labels = {
                            str(k): str(v) for k, v in _attrs_to_dict(dp.attributes).items()
                        }
                        records.append(
                            {
                                "service_name": service_name,
                                "environment": environment,
                                "metric_name": metric.name[:120],
                                "metric_type": m_type,
                                "unit": (metric.unit or "1")[:32],
                                "value": val,
                                "labels": labels,
                                "timestamp": _ns_to_datetime(dp.time_unix_nano),
                                "is_simulated": False,
                            }
                        )
                    continue
                else:
                    continue

                for dp in points:
                    val_kind = dp.WhichOneof("value")
                    val = float(dp.as_double) if val_kind == "as_double" else float(dp.as_int)
                    labels = {str(k): str(v) for k, v in _attrs_to_dict(dp.attributes).items()}
                    records.append(
                        {
                            "service_name": service_name,
                            "environment": environment,
                            "metric_name": metric.name[:120],
                            "metric_type": m_type,
                            "unit": (metric.unit or "1")[:32],
                            "value": val,
                            "labels": labels,
                            "timestamp": _ns_to_datetime(dp.time_unix_nano),
                            "is_simulated": False,
                        }
                    )
    return records, protocol


def _map_log_severity(severity_text: str, severity_number: int) -> str:
    upper = severity_text.strip().upper()
    if upper in {"DEBUG", "INFO", "WARN", "WARNING", "ERROR", "CRITICAL", "FATAL"}:
        if upper == "WARNING":
            return "WARN"
        if upper == "FATAL":
            return "CRITICAL"
        return upper
    if severity_number >= 21:
        return "CRITICAL"
    if severity_number >= 17:
        return "ERROR"
    if severity_number >= 13:
        return "WARN"
    if severity_number >= 9:
        return "INFO"
    return "DEBUG"


def decode_otlp_logs(
    raw_body: bytes, content_type: str, *, default_environment: str
) -> tuple[list[dict[str, Any]], str]:
    """Decode OTLP ExportLogsServiceRequest into LogIngestItem dicts."""
    req, protocol = _parse_proto_request(raw_body, content_type, ExportLogsServiceRequest)
    records: list[dict[str, Any]] = []

    for res_logs in req.resource_logs:
        res_attrs = _attrs_to_dict(res_logs.resource.attributes)
        service_name, environment = _extract_resource_context(res_attrs, default_environment)
        for scope_logs in res_logs.scope_logs:
            source = (scope_logs.scope.name or "otlp")[:120]
            for log_rec in scope_logs.log_records:
                body_val = _any_value_to_python(log_rec.body)
                message = str(body_val) if body_val != "" else "(empty log)"
                ts_ns = log_rec.time_unix_nano or log_rec.observed_time_unix_nano
                attrs, _ = redact_mapping(_attrs_to_dict(log_rec.attributes))
                records.append(
                    {
                        "service_name": service_name,
                        "environment": environment,
                        "timestamp": _ns_to_datetime(ts_ns),
                        "level": _map_log_severity(
                            log_rec.severity_text, int(log_rec.severity_number)
                        ),
                        "message": message[:8000],
                        "source": source,
                        "trace_id": log_rec.trace_id.hex()[:64] if log_rec.trace_id else None,
                        "span_id": log_rec.span_id.hex()[:32] if log_rec.span_id else None,
                        "attributes": attrs,
                        "is_simulated": False,
                    }
                )
    return records, protocol
