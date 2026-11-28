import type {
  ApprovalRecord,
  DemoCatalogResponse,
  HealthResponse,
  OperationExecutionRecord,
  RunDetail,
  RunEventsResponse,
  RunSummary,
  StrategyKind,
} from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string;

  constructor(status: number, code: string, message: string, requestId: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

interface RawErrorPayload {
  error?: {
    code?: string;
    message?: string;
    request_id?: string;
  };
  detail?: string | { code?: string; message?: string };
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/fw${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });

  const reqId = res.headers.get("x-request-id") || "unknown";
  if (!res.ok) {
    let code = `HTTP_${res.status}`;
    let message = `Request failed with status ${res.status}.`;
    let payloadReqId = reqId;
    try {
      const parsed = (await res.json()) as RawErrorPayload;
      if (parsed.error) {
        code = parsed.error.code || code;
        message = parsed.error.message || message;
        payloadReqId = parsed.error.request_id || payloadReqId;
      } else if (typeof parsed.detail === "string") {
        message = parsed.detail;
      } else if (parsed.detail && typeof parsed.detail === "object") {
        code = parsed.detail.code || code;
        message = parsed.detail.message || message;
      }
    } catch {
      // Keep safe fallback message
    }
    throw new ApiError(res.status, code, message, payloadReqId);
  }
  return (await res.json()) as T;
}

export const fwApi = {
  getHealth(): Promise<HealthResponse> {
    return requestJson<HealthResponse>("/health");
  },

  getDemoCatalog(): Promise<DemoCatalogResponse> {
    return requestJson<DemoCatalogResponse>("/v1/demo");
  },

  listRuns(limit = 25): Promise<{ runs: RunSummary[] }> {
    return requestJson<{ runs: RunSummary[] }>(`/v1/runs?limit=${limit}`);
  },

  createRun(input: {
    scenario_id: string;
    intent: string;
    strategy: StrategyKind;
  }): Promise<{ run_id: string; state: string; run: RunDetail }> {
    return requestJson<{ run_id: string; state: string; run: RunDetail }>("/v1/runs", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  getRun(runId: string): Promise<RunDetail> {
    return requestJson<RunDetail>(`/v1/runs/${encodeURIComponent(runId)}`);
  },

  getRunEvents(runId: string, afterSeq = 0): Promise<RunEventsResponse> {
    return requestJson<RunEventsResponse>(
      `/v1/runs/${encodeURIComponent(runId)}/events?after=${afterSeq}`,
    );
  },

  approveApply(
    runId: string,
    payload: {
      candidate_id: string;
      evidence_digest: string;
      expected_target_digest: string;
      approved_by?: string;
    },
  ): Promise<ApprovalRecord> {
    return requestJson<ApprovalRecord>(`/v1/runs/${encodeURIComponent(runId)}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  applyApproved(
    runId: string,
    payload: { approval_id: string; idempotency_key: string },
  ): Promise<{ run: RunDetail; operation: OperationExecutionRecord }> {
    return requestJson<{ run: RunDetail; operation: OperationExecutionRecord }>(
      `/v1/runs/${encodeURIComponent(runId)}/apply`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  },

  approveRollback(
    runId: string,
    payload: { expected_current_digest: string; approved_by?: string },
  ): Promise<ApprovalRecord> {
    return requestJson<ApprovalRecord>(
      `/v1/runs/${encodeURIComponent(runId)}/rollback/approve`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  },

  executeRollback(
    runId: string,
    payload: { approval_id: string; idempotency_key: string },
  ): Promise<{ run: RunDetail; operation: OperationExecutionRecord }> {
    return requestJson<{ run: RunDetail; operation: OperationExecutionRecord }>(
      `/v1/runs/${encodeURIComponent(runId)}/rollback`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  },

  reconcileRun(runId: string): Promise<RunDetail> {
    return requestJson<RunDetail>(`/v1/runs/${encodeURIComponent(runId)}/reconcile`, {
      method: "POST",
    });
  },

  resetDemo(payload: {
    scope: "sandbox" | "both";
    confirm_phrase: string;
  }): Promise<{ reset: boolean; scope: string; env_digests: Record<string, string> }> {
    return requestJson<{ reset: boolean; scope: string; env_digests: Record<string, string> }>(
      "/v1/demo/reset",
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  },

  reportUrl(runId: string, format: "json" | "markdown"): string {
    return `/api/fw/v1/runs/${encodeURIComponent(runId)}/report?format=${format}`;
  },
};
