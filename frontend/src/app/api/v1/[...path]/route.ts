import {type NextRequest} from "next/server";

const forward = [
  "accept", "content-type", "cookie", "x-csrf-token", "idempotency-key",
  "origin", "user-agent", "accept-language", "x-request-id", "if-match", "x-org-id",
];
const expose = ["content-type", "content-disposition", "x-request-id", "retry-after", "etag"];

function pick(source: Headers, names: string[]) {
  const headers = new Headers();
  for (const name of names) {
    const value = source.get(name);
    if (value) headers.set(name,value);
  }
  return headers;
}

async function relay(request: NextRequest, context: {params: Promise<{path: string[]}>}) {
  const {path} = await context.params;
  if (!path.every(segment => /^[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*$/.test(segment))) {
    return Response.json({error:{code:"invalid_path"}}, {status:400});
  }
  if (request.headers.get("sec-fetch-site") === "cross-site" && request.method !== "GET") {
    return Response.json({error:{code:"invalid_origin"}}, {status:403});
  }
  if (Number(request.headers.get("content-length")) > 12 * 1024 * 1024) {
    return Response.json({error:{code:"payload_too_large"}},{status:413});
  }
  const base = process.env.API_URL || "http://127.0.0.1:8000";
  const url = new URL("/api/v1/" + path.join("/"),base);
  url.search = request.nextUrl.search;
  const init: RequestInit & {duplex: "half"} = {
    method: request.method, headers: pick(request.headers, forward),
    body: request.body, duplex: "half", redirect:"manual", cache:"no-store",
    signal: AbortSignal.any([request.signal, AbortSignal.timeout(90_000)]),
  };
  try {
    const result = await fetch(url,init);
    const headers = pick(result.headers,expose);
    headers.set("cache-control","private, no-store");
    headers.set("content-security-policy","default-src 'none'; frame-ancestors 'none'; sandbox");
    for (const cookie of result.headers.getSetCookie()) headers.append("set-cookie", cookie);
    return new Response(result.body, {status:result.status,headers});
  } catch {
    return Response.json({error:{code:"upstream_unavailable"}}, {status:502});
  }
}
export { relay as GET, relay as POST, relay as PUT, relay as PATCH, relay as DELETE };
