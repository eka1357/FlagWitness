import { NextRequest, NextResponse } from "next/server";

const UPSTREAM_BASE = (process.env.FLAGWITNESS_API_URL || "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
): Promise<NextResponse> {
  const { path } = await context.params;
  const joined = path.map((seg) => encodeURIComponent(seg)).join("/");
  const search = request.nextUrl.search || "";
  const upstreamUrl = `${UPSTREAM_BASE}/${joined}${search}`;

  const headers = new Headers();
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const accept = request.headers.get("accept");
  if (accept) headers.set("accept", accept);
  const reqId = request.headers.get("x-request-id");
  if (reqId) headers.set("x-request-id", reqId);

  const method = request.method.toUpperCase();
  const body = method === "GET" || method === "HEAD" ? undefined : await request.text();

  try {
    const upstream = await fetch(upstreamUrl, {
      method,
      headers,
      body,
      cache: "no-store",
    });

    const outHeaders = new Headers();
    const resType = upstream.headers.get("content-type");
    if (resType) outHeaders.set("content-type", resType);
    const outReqId = upstream.headers.get("x-request-id");
    if (outReqId) outHeaders.set("x-request-id", outReqId);
    outHeaders.set("cache-control", "no-store");

    const text = await upstream.text();
    return new NextResponse(text, {
      status: upstream.status,
      headers: outHeaders,
    });
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "BACKEND_UNREACHABLE",
          message:
            "FlagWitness API server is not reachable on loopback. Start FastAPI on 127.0.0.1:8000 and retry.",
          request_id: "proxy-offline",
        },
      },
      { status: 503 },
    );
  }
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return proxyRequest(request, context);
}
