/*!
 * FrontDesk website chat loader.
 * Usage:
 *   <script src="https://YOUR-DOMAIN/widget.js" data-site="college.edu.np" async></script>
 * Optional: data-color="#3b5bdb" data-position="left|right"
 */
(function () {
  if (window.__fdChatLoaded) return;
  window.__fdChatLoaded = true;
  var script = document.currentScript;
  var origin = new URL(script.src).origin;
  var site = script.getAttribute("data-site") || location.hostname;
  var color = script.getAttribute("data-color") || "#3b5bdb";
  var side = script.getAttribute("data-position") === "left" ? "left" : "right";

  var button = document.createElement("button");
  button.setAttribute("aria-label", "Chat with us");
  button.innerHTML =
    '<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/></svg>';
  button.style.cssText =
    "position:fixed;bottom:20px;" + side + ":20px;width:56px;height:56px;border-radius:50%;border:0;cursor:pointer;" +
    "display:flex;align-items:center;justify-content:center;box-shadow:0 6px 20px rgba(0,0,0,.25);z-index:2147483646;background:" + color;

  var frame = null;
  function open() {
    if (!frame) {
      frame = document.createElement("iframe");
      frame.title = "Chat with admissions";
      frame.src = origin + "/widget/chat?site=" + encodeURIComponent(site) + "&page=" + encodeURIComponent(location.href);
      frame.allow = "clipboard-write";
      frame.style.cssText =
        "position:fixed;bottom:88px;" + side + ":20px;width:min(380px,calc(100vw - 40px));height:min(600px,calc(100vh - 120px));" +
        "border:0;border-radius:16px;box-shadow:0 12px 40px rgba(0,0,0,.25);z-index:2147483647;background:#fff";
      document.body.appendChild(frame);
    }
    frame.style.display = "block";
  }
  function close() {
    if (frame) frame.style.display = "none";
  }
  button.addEventListener("click", function () {
    if (frame && frame.style.display !== "none") close();
    else open();
  });
  window.addEventListener("message", function (e) {
    if (e.origin === origin && e.data && e.data.type === "fd-chat:close") close();
  });
  document.body.appendChild(button);
})();
