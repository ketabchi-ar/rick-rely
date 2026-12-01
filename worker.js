import { connect } from "cloudflare:sockets";

/**
 * Rick Rely — Lightweight WebSocket-to-TCP Stream Bridge for Cloudflare Workers
 * Supports outbound TCP streams via cloudflare:sockets and DoH for port-53 datagrams.
 */

const DEFAULT_TOKEN = "__UUID_PLACEHOLDER__";
const DEFAULT_FALLBACK = "__PROXY_IP_PLACEHOLDER__";

export default {
  async fetch(request, env) {
    try {
      const upgradeHeader = request.headers.get("Upgrade");
      if (!upgradeHeader || upgradeHeader.toLowerCase() !== "websocket") {
        return new Response(
          JSON.stringify({
            service: "Rick Rely",
            status: "ok",
            transport: "ws-tcp",
          }),
          {
            status: 200,
            headers: { "content-type": "application/json; charset=utf-8" },
          }
        );
      }

      const authHex = (env.UUID || DEFAULT_TOKEN).replace(/-/g, "").toLowerCase();
      const fallbackAddr = env.PROXY_IP || (DEFAULT_FALLBACK.startsWith("__") ? "" : DEFAULT_FALLBACK);

      return await handleStreamSocket(request, authHex, fallbackAddr);
    } catch (err) {
      return new Response(err?.message || "Internal Error", { status: 500 });
    }
  },
};

async function handleStreamSocket(request, authHex, fallbackAddr) {
  const pair = new WebSocketPair();
  const [client, server] = Object.values(pair);
  server.accept();

  let remoteSocket = null;
  let datagramWriter = null;
  let isDnsStream = false;
  let targetLog = "";

  const earlyDataHeader = request.headers.get("sec-websocket-protocol") || "";
  const wsReadable = makeWebSocketReadableStream(server, earlyDataHeader);

  wsReadable
    .pipeTo(
      new WritableStream({
        async write(chunk) {
          if (isDnsStream && datagramWriter) {
            await datagramWriter(chunk);
            return;
          }

          if (remoteSocket) {
            const writer = remoteSocket.writable.getWriter();
            await writer.write(chunk);
            writer.releaseLock();
            return;
          }

          const parsed = parseStreamHeader(chunk, authHex);
          if (parsed.hasError) {
            throw new Error(parsed.message);
          }

          const ackHeader = new Uint8Array([parsed.version, 0]);
          const initialPayload = chunk.slice(parsed.payloadOffset);
          targetLog = `${parsed.host}:${parsed.port}`;

          if (parsed.isDatagram) {
            if (parsed.port !== 53) {
              throw new Error("Datagram relay is restricted to port 53");
            }
            isDnsStream = true;
            datagramWriter = await handleDnsDatagram(server, ackHeader);
            if (initialPayload.byteLength > 0) {
              await datagramWriter(initialPayload);
            }
            return;
          }

          remoteSocket = await openTcpWithFallback(
            parsed.host,
            parsed.port,
            fallbackAddr
          );

          if (initialPayload.byteLength > 0) {
            const writer = remoteSocket.writable.getWriter();
            await writer.write(initialPayload);
            writer.releaseLock();
          }

          pipeRemoteToWebSocket(remoteSocket, server, ackHeader);
        },
        close() {
          safeCloseSocket(remoteSocket);
        },
        abort() {
          safeCloseSocket(remoteSocket);
        },
      })
    )
    .catch((err) => {
      console.error(`Stream error [${targetLog}]:`, err?.message || err);
      safeCloseWebSocket(server);
      safeCloseSocket(remoteSocket);
    });

  return new Response(null, {
    status: 101,
    webSocket: client,
  });
}

async function openTcpWithFallback(hostname, port, fallbackAddr) {
  try {
    const sock = connect({ hostname, port });
    await sock.opened;
    return sock;
  } catch (err) {
    if (!fallbackAddr) {
      throw err;
    }
    const [fbHost, fbPortStr] = fallbackAddr.split(":");
    const fbPort = fbPortStr ? parseInt(fbPortStr, 10) : port;
    const sock = connect({ hostname: fbHost, port: fbPort });
    await sock.opened;
    return sock;
  }
}

function pipeRemoteToWebSocket(remoteSocket, server, ackHeader) {
  let headerSent = false;
  remoteSocket.readable
    .pipeTo(
      new WritableStream({
        write(chunk) {
          if (server.readyState !== 1) {
            return;
          }
          if (!headerSent) {
            const combined = new Uint8Array(ackHeader.byteLength + chunk.byteLength);
            combined.set(ackHeader, 0);
            combined.set(new Uint8Array(chunk), ackHeader.byteLength);
            server.send(combined);
            headerSent = true;
          } else {
            server.send(chunk);
          }
        },
        close() {
          safeCloseWebSocket(server);
        },
        abort() {
          safeCloseWebSocket(server);
        },
      })
    )
    .catch(() => {
      safeCloseWebSocket(server);
    });
}

async function handleDnsDatagram(server, ackHeader) {
  let headerSent = false;
  const transform = new TransformStream({
    transform(chunk, controller) {
      const bytes = new Uint8Array(chunk);
      let offset = 0;
      while (offset + 2 <= bytes.length) {
        const len = (bytes[offset] << 8) | bytes[offset + 1];
        offset += 2;
        if (offset + len <= bytes.length) {
          controller.enqueue(bytes.slice(offset, offset + len));
          offset += len;
        } else {
          break;
        }
      }
    },
  });

  transform.readable
    .pipeTo(
      new WritableStream({
        async write(dnsQuery) {
          const resp = await fetch("https://1.1.1.1/dns-query", {
            method: "POST",
            headers: { "content-type": "application/dns-message" },
            body: dnsQuery,
          });
          const result = new Uint8Array(await resp.arrayBuffer());
          const lenPrefix = new Uint8Array([(result.byteLength >> 8) & 0xff, result.byteLength & 0xff]);
          if (server.readyState !== 1) return;

          if (!headerSent) {
            const out = new Uint8Array(ackHeader.byteLength + 2 + result.byteLength);
            out.set(ackHeader, 0);
            out.set(lenPrefix, ackHeader.byteLength);
            out.set(result, ackHeader.byteLength + 2);
            server.send(out);
            headerSent = true;
          } else {
            const out = new Uint8Array(2 + result.byteLength);
            out.set(lenPrefix, 0);
            out.set(result, 2);
            server.send(out);
          }
        },
      })
    )
    .catch(() => {
      safeCloseWebSocket(server);
    });

  const writer = transform.writable.getWriter();
  return async (chunk) => {
    await writer.write(chunk);
  };
}

function makeWebSocketReadableStream(server, earlyDataHeader) {
  return new ReadableStream({
    start(controller) {
      server.addEventListener("message", (event) => {
        if (event.data instanceof ArrayBuffer) {
          controller.enqueue(new Uint8Array(event.data));
        } else if (ArrayBuffer.isView(event.data)) {
          controller.enqueue(new Uint8Array(event.data.buffer, event.data.byteOffset, event.data.byteLength));
        }
      });
      server.addEventListener("close", () => {
        try {
          controller.close();
        } catch {}
      });
      server.addEventListener("error", (err) => {
        controller.error(err);
      });

      if (earlyDataHeader) {
        try {
          const decoded = base64UrlToUint8Array(earlyDataHeader);
          if (decoded.byteLength > 0) {
            controller.enqueue(decoded);
          }
        } catch {}
      }
    },
    cancel() {
      safeCloseWebSocket(server);
    },
  });
}

function parseStreamHeader(buffer, expectedAuthHex) {
  const bytes = buffer instanceof Uint8Array ? buffer : new Uint8Array(buffer);
  if (bytes.byteLength < 24) {
    return { hasError: true, message: "Invalid header length" };
  }

  const version = bytes[0];
  let tokenHex = "";
  for (let i = 1; i <= 16; i++) {
    tokenHex += bytes[i].toString(16).padStart(2, "0");
  }
  if (tokenHex !== expectedAuthHex) {
    return { hasError: true, message: "Unauthorized token" };
  }

  const optLength = bytes[17];
  const cmdIndex = 18 + optLength;
  if (cmdIndex + 4 > bytes.byteLength) {
    return { hasError: true, message: "Truncated stream header" };
  }

  const cmd = bytes[cmdIndex];
  const isDatagram = cmd === 2;
  if (cmd !== 1 && cmd !== 2) {
    return { hasError: true, message: `Unsupported command: ${cmd}` };
  }

  const portIndex = cmdIndex + 1;
  const port = (bytes[portIndex] << 8) | bytes[portIndex + 1];

  const addrTypeIndex = portIndex + 2;
  const addrType = bytes[addrTypeIndex];
  let addrValIndex = addrTypeIndex + 1;
  let host = "";
  let addrLen = 0;

  if (addrType === 1) {
    addrLen = 4;
    if (addrValIndex + 4 > bytes.byteLength) {
      return { hasError: true, message: "Truncated IPv4 address" };
    }
    host = Array.from(bytes.slice(addrValIndex, addrValIndex + 4)).join(".");
  } else if (addrType === 2) {
    addrLen = bytes[addrValIndex];
    addrValIndex += 1;
    if (addrValIndex + addrLen > bytes.byteLength) {
      return { hasError: true, message: "Truncated domain address" };
    }
    host = new TextDecoder().decode(
      bytes.slice(addrValIndex, addrValIndex + addrLen)
    );
  } else if (addrType === 3) {
    addrLen = 16;
    if (addrValIndex + 16 > bytes.byteLength) {
      return { hasError: true, message: "Truncated IPv6 address" };
    }
    const view = new DataView(bytes.buffer, bytes.byteOffset + addrValIndex, 16);
    const parts = [];
    for (let i = 0; i < 8; i++) {
      parts.push(view.getUint16(i * 2).toString(16));
    }
    host = `[${parts.join(":")}]`;
  } else {
    return { hasError: true, message: `Invalid address type: ${addrType}` };
  }

  return {
    hasError: false,
    version,
    isDatagram,
    host,
    port,
    payloadOffset: addrValIndex + addrLen,
  };
}

function base64UrlToUint8Array(str) {
  const b64 = str.replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }
  return out;
}

function safeCloseWebSocket(ws) {
  try {
    if (ws && (ws.readyState === 1 || ws.readyState === 0)) {
      ws.close(1000, "Normal Closure");
    }
  } catch {}
}

function safeCloseSocket(sock) {
  try {
    if (sock) {
      sock.close();
    }
  } catch {}
}
