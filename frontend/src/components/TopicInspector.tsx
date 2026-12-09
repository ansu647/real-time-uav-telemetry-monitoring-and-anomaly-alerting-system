import type { ChannelAvailability, TopicInfo } from "../types/telemetry";

interface TopicInspectorProps {
  topics: TopicInfo[];
  channels: ChannelAvailability[];
  telemetryNotes: string[];
}

export function TopicInspector({ topics, channels, telemetryNotes }: TopicInspectorProps) {
  return (
    <div className="inspector-layout">
      <section className="panel-card">
        <div className="panel-header">
          <h2>Telemetry integrity & preprocessing notes</h2>
        </div>
        <ul className="notes-list">
          {telemetryNotes.map((note, idx) => (
            <li key={idx}>{note}</li>
          ))}
        </ul>
      </section>

      <section className="panel-card">
        <div className="panel-header">
          <h2>Normalized channel availability & unit conversions</h2>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Channel</th>
                <th>Status</th>
                <th>Source topic / field</th>
                <th>Unit conversion</th>
                <th className="num-col">Samples</th>
                <th>Notes</th>
              </tr>
            </thead>
            <tbody>
              {channels.map((ch) => (
                <tr key={ch.channel_id}>
                  <td>
                    <div className="channel-name-cell">{ch.label}</div>
                    <code className="muted-code">{ch.channel_id}</code>
                  </td>
                  <td>
                    <span
                      className={`status-pill ${ch.available ? "status-ok" : "status-not_available"}`}
                    >
                      {ch.available ? (ch.is_derived ? "Derived" : "Available") : "Not available"}
                    </span>
                  </td>
                  <td>
                    {ch.source_topic ? <code>{ch.source_topic}</code> : <span className="muted">—</span>}
                  </td>
                  <td className="mono-num">
                    {ch.source_unit ? `${ch.source_unit} -> ${ch.unit}` : ch.unit}
                  </td>
                  <td className="num-col mono-num">{ch.sample_count.toLocaleString()}</td>
                  <td className="explanation-cell">{ch.notes || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel-card">
        <div className="panel-header">
          <h2>Extracted PX4 ULog topics ({topics.length})</h2>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Topic name</th>
                <th className="num-col">Multi ID</th>
                <th className="num-col">Samples</th>
                <th className="num-col">Rate (Hz)</th>
                <th className="num-col">Span (s)</th>
                <th className="num-col">Dropped non-mono</th>
                <th>Fields (sample)</th>
              </tr>
            </thead>
            <tbody>
              {topics.map((t) => (
                <tr key={`${t.name}-${t.multi_id}`}>
                  <td>
                    <code>{t.name}</code>
                  </td>
                  <td className="num-col mono-num">{t.multi_id}</td>
                  <td className="num-col mono-num">{t.sample_count.toLocaleString()}</td>
                  <td className="num-col mono-num">
                    {t.sampling_rate_hz !== null ? t.sampling_rate_hz.toFixed(1) : "—"}
                  </td>
                  <td className="num-col mono-num">{t.duration_sec.toFixed(2)}</td>
                  <td className="num-col mono-num">{t.non_monotonic_dropped}</td>
                  <td className="fields-cell">
                    {t.fields.slice(0, 6).join(", ")}
                    {t.fields.length > 6 ? ` (+${t.fields.length - 6} more)` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
