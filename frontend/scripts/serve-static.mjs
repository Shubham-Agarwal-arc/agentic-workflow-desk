import http from "node:http";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";

const root = path.resolve(process.cwd(), "out");
const port = Number(process.env.PORT ?? 3000);
const mimeTypes = new Map([
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".mjs", "text/javascript; charset=utf-8"],
  [".css", "text/css; charset=utf-8"],
  [".json", "application/json; charset=utf-8"],
  [".svg", "image/svg+xml"],
  [".png", "image/png"],
  [".jpg", "image/jpeg"],
  [".jpeg", "image/jpeg"],
  [".webp", "image/webp"],
  [".ico", "image/x-icon"],
  [".woff", "font/woff"],
  [".woff2", "font/woff2"],
  [".txt", "text/plain; charset=utf-8"],
]);

function resolveCandidates(requestPath) {
  let decoded;
  try {
    decoded = decodeURIComponent(requestPath);
  } catch {
    return [];
  }

  if (decoded.includes(String.fromCharCode(0)) || decoded.includes("\\")) return [];
  const relative = decoded.split("/").filter(Boolean).join(path.sep);
  const target = path.resolve(root, relative);
  if (target !== root && !target.startsWith(root + path.sep)) return [];

  return [
    target,
    target.endsWith(".html") ? target : target + ".html",
    path.join(target, "index.html"),
  ];
}

const server = http.createServer(async (request, response) => {
  if (request.method !== "GET" && request.method !== "HEAD") {
    response.writeHead(405, { Allow: "GET, HEAD", "Cache-Control": "no-store" });
    response.end();
    return;
  }

  const pathname = new URL(request.url ?? "/", "http://127.0.0.1").pathname;
  let filePath;
  for (const candidate of resolveCandidates(pathname)) {
    try {
      const info = await stat(candidate);
      if (info.isFile()) {
        filePath = candidate;
        break;
      }
    } catch {
      // Try the next static-export route shape.
    }
  }

  const notFound = !filePath;
  filePath ??= path.join(root, "404.html");
  try {
    const body = await readFile(filePath);
    response.writeHead(notFound ? 404 : 200, {
      "Content-Type": mimeTypes.get(path.extname(filePath).toLowerCase()) ?? "application/octet-stream",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "strict-origin-when-cross-origin",
      "Cache-Control": filePath.endsWith(".html") ? "no-store" : "public, max-age=31536000, immutable",
      "Content-Length": String(body.length),
    });
    response.end(request.method === "HEAD" ? undefined : body);
  } catch {
    response.writeHead(404, {
      "Content-Type": "text/plain; charset=utf-8",
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "no-store",
    });
    response.end(request.method === "HEAD" ? undefined : "Not found");
  }
});

server.listen(port, "127.0.0.1", () => {
  process.stdout.write(\`Serving static export at http://127.0.0.1:\${port}\n\`);
});
