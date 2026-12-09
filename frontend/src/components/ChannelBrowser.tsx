import { Download } from "lucide-react";
import { buildCsvExportUrl } from "../api/client";
import type { ChannelAvailability } from "../types/telemetry";
import { CHANNEL_GROUPS, TRACE_STYLES } from "../utils/telemetry";

interface ChannelBrowserProps {
  flightId: string;
  channels: ChannelAvailability[];
  selectedChannels: string[];
  onToggleChannel: (channelId: string) => void;
  onSelectDefaults: () => void;
  onClearAll: () => void;
}

export function ChannelBrowser({
  flightId,
  channels,
  selectedChannels,
  onToggleChannel,
  onSelectDefaults,
  onClearAll,
}: ChannelBrowserProps) {
  const channelMap = new Map(channels.map((ch) => [ch.channel_id, ch]));
  const groupedIds = new Set(CHANNEL_GROUPS.flatMap((g) => g.channelIds));
  const extraChannels = channels.filter((ch) => !groupedIds.has(ch.channel_id));

  const renderChannelRow = (ch: ChannelAvailability) => {
    const selectedIndex = selectedChannels.indexOf(ch.channel_id);
    const isSelected = selectedIndex !== -1;
    const style = isSelected ? TRACE_STYLES[selectedIndex % TRACE_STYLES.length] : null;

    return (
      <button
        key={ch.channel_id}
        type="button"
        disabled={!ch.available}
        className={`channel-row ${isSelected ? "channel-row-active" : ""} ${
          !ch.available ? "channel-row-missing" : ""
        }`}
        onClick={() => onToggleChannel(ch.channel_id)}
        aria-pressed={isSelected}
        title={
          ch.available
            ? `${ch.label} — ${ch.source_topic} (${ch.sample_count} samples)`
            : `${ch.label}: Not available in this ULog`
        }
      >
        <span
          className="channel-swatch"
          style={
            style
              ? {
                  backgroundColor: style.color,
                  borderStyle: style.dash === "solid" ? "solid" : "dashed",
                }
              : undefined
          }
          aria-hidden="true"
        />
        <span className="channel-row-main">
          <span className="channel-row-label">{ch.label}</span>
          <span className="channel-row-meta mono-num">
            {ch.available
              ? `${ch.sample_count.toLocaleString()} pts · ${ch.unit}`
              : "NOT IN LOG"}
          </span>
        </span>
      </button>
    );
  };

  return (
    <aside className="console-rail rail-left" aria-label="Telemetry channel browser">
      <div className="rail-header">
        <div>
          <h2 className="rail-title">Channel Browser</h2>
          <p className="rail-subtitle mono-num">
            {selectedChannels.length} active ·{" "}
            {channels.filter((c) => c.available).length}/{channels.length} available
          </p>
        </div>
        <div className="rail-mini-actions">
          <button type="button" className="btn-link" onClick={onSelectDefaults}>
            Defaults
          </button>
          <button
            type="button"
            className="btn-link"
            onClick={onClearAll}
            disabled={selectedChannels.length === 0}
          >
            Clear
          </button>
        </div>
      </div>

      <div className="channel-groups-scroll">
        {CHANNEL_GROUPS.map((group) => {
          const items = group.channelIds
            .map((id) => channelMap.get(id))
            .filter((c): c is ChannelAvailability => Boolean(c));
          if (items.length === 0) return null;
          return (
            <div key={group.id} className="channel-group">
              <div className="channel-group-title">{group.label}</div>
              <div className="channel-group-list">{items.map(renderChannelRow)}</div>
            </div>
          );
        })}

        {extraChannels.length > 0 && (
          <div className="channel-group">
            <div className="channel-group-title">Other Channels</div>
            <div className="channel-group-list">{extraChannels.map(renderChannelRow)}</div>
          </div>
        )}
      </div>

      <div className="rail-footer">
        <a
          className={`btn btn-instrument btn-full ${
            selectedChannels.length === 0 ? "btn-disabled" : ""
          }`}
          href={
            selectedChannels.length > 0
              ? buildCsvExportUrl(flightId, selectedChannels)
              : undefined
          }
          download
          aria-disabled={selectedChannels.length === 0}
        >
          <Download size={14} strokeWidth={1.6} />
          <span>Export selected CSV</span>
        </a>
      </div>
    </aside>
  );
}
