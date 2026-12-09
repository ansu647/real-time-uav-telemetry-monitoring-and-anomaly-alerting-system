"""Explainable rule-based anomaly checks separated from ULog parsing."""

from __future__ import annotations

from .models import AnomalyAlert, ChannelSeries, RuleEvaluationSummary, RuleThresholds

ALERT_COALESCE_SEC = 2.0


def _evaluate_low_battery(
    series: dict[str, ChannelSeries],
    thresholds: RuleThresholds,
) -> tuple[RuleEvaluationSummary, list[AnomalyAlert]]:
    rule_id = "low_battery_voltage"
    rule_name = "Low Battery Voltage"
    channel = "battery_voltage_v"
    limit = thresholds.low_battery_voltage_v

    bat = series.get(channel)
    if bat is None or not bat.values:
        return (
            RuleEvaluationSummary(
                rule_id=rule_id,
                rule_name=rule_name,
                channel=channel,
                status="not_available",
                configured_threshold=limit,
                unit="V",
                alert_count=0,
                explanation="Battery voltage topic is not available in this log; rule skipped (not treated as fault).",
            ),
            [],
        )

    alerts: list[AnomalyAlert] = []
    last_alert_t: float | None = None
    last_severity: str | None = None
    for t_val, v in zip(bat.t_sec, bat.values):
        if v < limit:
            severity = "critical" if v < (limit - 0.8) else "warning"
            in_window = last_alert_t is not None and (t_val - last_alert_t) < ALERT_COALESCE_SEC
            should_emit = not in_window or (severity == "critical" and last_severity != "critical")
            if should_emit:
                alerts.append(
                    AnomalyAlert(
                        alert_id=f"{rule_id}-{len(alerts) + 1}",
                        rule_id=rule_id,
                        rule_name=rule_name,
                        severity=severity,
                        channel=channel,
                        t_sec=round(t_val, 3),
                        observed_value=round(v, 3),
                        threshold_value=round(limit, 3),
                        unit="V",
                        explanation=(
                            f"Rule-based indicator (review candidate): battery voltage dropped to "
                            f"{v:.2f} V below the illustrative {limit:.2f} V threshold."
                        ),
                    )
                )
                last_alert_t = t_val
                last_severity = severity

    status = "alert" if alerts else "ok"
    summary_text = (
        f"Flagged {len(alerts)} low-voltage event(s) below illustrative {limit:.2f} V threshold."
        if alerts
        else f"All {len(bat.values)} voltage samples stayed at or above {limit:.2f} V."
    )
    return (
        RuleEvaluationSummary(
            rule_id=rule_id,
            rule_name=rule_name,
            channel=channel,
            status=status,
            configured_threshold=limit,
            unit="V",
            alert_count=len(alerts),
            explanation=summary_text,
        ),
        alerts,
    )


def _evaluate_gps_gap(
    series: dict[str, ChannelSeries],
    thresholds: RuleThresholds,
) -> tuple[RuleEvaluationSummary, list[AnomalyAlert]]:
    rule_id = "gps_update_gap"
    rule_name = "GPS Update Gap"
    limit = thresholds.gps_gap_max_sec

    gps_series = (
        series.get("gps_altitude_m")
        or series.get("gps_lat_deg")
        or series.get("gps_satellites")
        or series.get("gps_fix_type")
    )
    if gps_series is None or len(gps_series.t_sec) < 2:
        return (
            RuleEvaluationSummary(
                rule_id=rule_id,
                rule_name=rule_name,
                channel="gps",
                status="not_available",
                configured_threshold=limit,
                unit="s",
                alert_count=0,
                explanation="GPS topic is missing or has fewer than 2 samples; timestamp-gap check skipped.",
            ),
            [],
        )

    alerts: list[AnomalyAlert] = []
    ts = gps_series.t_sec
    for idx in range(1, len(ts)):
        dt = ts[idx] - ts[idx - 1]
        if dt > limit:
            severity = "critical" if dt >= (limit * 2.5) else "warning"
            alerts.append(
                AnomalyAlert(
                    alert_id=f"{rule_id}-{len(alerts) + 1}",
                    rule_id=rule_id,
                    rule_name=rule_name,
                    severity=severity,
                    channel=gps_series.channel_id,
                    t_sec=round(ts[idx], 3),
                    observed_value=round(dt, 3),
                    threshold_value=round(limit, 3),
                    unit="s",
                    explanation=(
                        f"Rule-based indicator (review candidate): elapsed time between GPS updates "
                        f"reached {dt:.3f} s (exceeds illustrative {limit:.2f} s limit)."
                    ),
                )
            )

    status = "alert" if alerts else "ok"
    summary_text = (
        f"Flagged {len(alerts)} GPS timestamp gap(s) exceeding {limit:.2f} s."
        if alerts
        else f"GPS topic update intervals remained within {limit:.2f} s across {len(ts)} samples."
    )
    return (
        RuleEvaluationSummary(
            rule_id=rule_id,
            rule_name=rule_name,
            channel=gps_series.channel_id,
            status=status,
            configured_threshold=limit,
            unit="s",
            alert_count=len(alerts),
            explanation=summary_text,
        ),
        alerts,
    )


def _evaluate_rate_limit(
    series: dict[str, ChannelSeries],
    *,
    rule_id: str,
    rule_name: str,
    channel: str,
    limit: float,
    unit: str,
    missing_reason: str,
) -> tuple[RuleEvaluationSummary, list[AnomalyAlert]]:
    rate_series = series.get(channel)
    if rate_series is None or not rate_series.values:
        return (
            RuleEvaluationSummary(
                rule_id=rule_id,
                rule_name=rule_name,
                channel=channel,
                status="not_available",
                configured_threshold=limit,
                unit=unit,
                alert_count=0,
                explanation=missing_reason,
            ),
            [],
        )

    alerts: list[AnomalyAlert] = []
    last_alert_t: float | None = None
    last_severity: str | None = None
    for t_val, rate_val in zip(rate_series.t_sec, rate_series.values):
        mag = abs(rate_val)
        if mag > limit:
            severity = "critical" if mag > (limit * 1.5) else "warning"
            in_window = last_alert_t is not None and (t_val - last_alert_t) < ALERT_COALESCE_SEC
            should_emit = not in_window or (severity == "critical" and last_severity != "critical")
            if should_emit:
                alerts.append(
                    AnomalyAlert(
                        alert_id=f"{rule_id}-{len(alerts) + 1}",
                        rule_id=rule_id,
                        rule_name=rule_name,
                        severity=severity,
                        channel=channel,
                        t_sec=round(t_val, 3),
                        observed_value=round(rate_val, 3),
                        threshold_value=round(limit, 3),
                        unit=unit,
                        explanation=(
                            f"Rule-based indicator (review candidate): magnitude |{rate_val:.2f}| {unit} "
                            f"exceeded illustrative limit of {limit:.2f} {unit} (computed from elapsed dt)."
                        ),
                    )
                )
                last_alert_t = t_val
                last_severity = severity

    status = "alert" if alerts else "ok"
    summary_text = (
        f"Flagged {len(alerts)} rate-of-change spike(s) exceeding +/-{limit:.2f} {unit}."
        if alerts
        else f"Rate magnitude remained within +/-{limit:.2f} {unit} across {len(rate_series.values)} intervals."
    )
    return (
        RuleEvaluationSummary(
            rule_id=rule_id,
            rule_name=rule_name,
            channel=channel,
            status=status,
            configured_threshold=limit,
            unit=unit,
            alert_count=len(alerts),
            explanation=summary_text,
        ),
        alerts,
    )


def evaluate_anomaly_rules(
    series: dict[str, ChannelSeries],
    thresholds: RuleThresholds | None = None,
) -> tuple[list[RuleEvaluationSummary], list[AnomalyAlert]]:
    """Run all illustrative rule-based checks over parsed telemetry channels."""
    cfg = thresholds or RuleThresholds()

    evaluations = [
        _evaluate_low_battery(series, cfg),
        _evaluate_gps_gap(series, cfg),
        _evaluate_rate_limit(
            series,
            rule_id="excessive_alt_rate",
            rule_name="High Altitude Rate-of-Change",
            channel="alt_rate_mps",
            limit=cfg.max_alt_rate_mps,
            unit="m/s",
            missing_reason="Local altitude rate channel is unavailable; vertical-rate check skipped.",
        ),
        _evaluate_rate_limit(
            series,
            rule_id="excessive_speed_rate",
            rule_name="High Ground-Speed Rate-of-Change",
            channel="speed_rate_mps2",
            limit=cfg.max_speed_rate_mps2,
            unit="m/s^2",
            missing_reason="Ground-speed rate channel is unavailable; acceleration check skipped.",
        ),
    ]

    summaries: list[RuleEvaluationSummary] = []
    alerts: list[AnomalyAlert] = []
    for summary, rule_alerts in evaluations:
        summaries.append(summary)
        alerts.extend(rule_alerts)

    alerts.sort(key=lambda a: a.t_sec)
    return summaries, alerts
