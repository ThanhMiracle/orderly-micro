// fetch lets us keep the bearer token in the header, outside URLs and access logs.
export function watchEvents(path, token, onRefresh, onConnection) {
  let stopped = false;
  let retry, watchdog, controller;
  let delay = 1000;

  async function connect() {
    controller = new AbortController();
    function armTimeout() {
      clearTimeout(watchdog);
      watchdog = setTimeout(() => controller.abort(), 35000);
    }
    try {
      armTimeout();
      const response = await fetch("/api/" + path, {
        headers: { Authorization: "Bearer " + token, Accept: "text/event-stream" },
        signal: controller.signal,
        cache: "no-store",
      });
      if (!response.ok || !response.headers.get("content-type")?.startsWith("text/event-stream"))
        return;
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      while (!stopped) {
        const { value, done } = await reader.read();
        if (done || stopped) break;
        armTimeout();
        const frames = (buffer + value).split(/\r?\n\r?\n/);
        buffer = frames.pop();
        for (const frame of frames) {
          if (frame === "data: ready") {
            delay = 1000;
            onConnection(true);
            onRefresh();
          } else if (frame === "data: changed" || frame === "data: stock") {
            onRefresh(frame === "data: stock");
          }
        }
      }
    } catch {
      // The list falls back to polling until a subscription is acknowledged.
    } finally {
      clearTimeout(watchdog);
      if (!stopped) {
        onConnection(false);
        retry = setTimeout(connect, delay);
        delay = Math.min(15000, delay * 2);
      }
    }
  }

  connect();
  return () => {
    stopped = true;
    clearTimeout(retry);
    clearTimeout(watchdog);
    controller.abort();
  };
}
