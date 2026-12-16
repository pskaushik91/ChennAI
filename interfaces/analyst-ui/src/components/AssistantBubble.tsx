import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { ChatResponse } from "../types";
import { Badges } from "./Badges";
import { ConfigStamp } from "./ConfigStamp";
import { ProvenanceBlock } from "./ProvenanceBlock";

export function AssistantBubble({ response }: { response: ChatResponse }) {
  const isLimited = !!response.error_state || response.limitations.length > 0;
  return (
    <div className={`bubble assistant ${isLimited ? "limited" : ""}`}>
      <div className="bubble-role">ChennAI</div>
      <Badges response={response} />
      <div className="markdown">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{response.message_markdown}</ReactMarkdown>
      </div>
      {response.warnings.length > 0 && (
        <ul className="notice notice-warning">
          {response.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}
      {response.limitations.length > 0 && (
        <ul className="notice notice-limitation">
          {response.limitations.map((l, i) => (
            <li key={i}>{l}</li>
          ))}
        </ul>
      )}
      {response.agent_config && (
        <ConfigStamp stamp={response.agent_config} id={`stamp-${response.correlation_id}`} />
      )}
      <ProvenanceBlock response={response} />
    </div>
  );
}
