import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
RESULTS_PATH = os.path.join(PROJECT_ROOT, "test_results.json")
SCREENSHOTS_DIR = os.path.realpath(os.path.join(PROJECT_ROOT, "Screenshots"))


class ReportHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PROJECT_ROOT, **kwargs)

    def do_GET(self):
        if self.path == "/api/results":
            self._send_json(self._load_results())
            return
        super().do_GET()

    def do_POST(self):
        if self.path != "/api/results":
            self.send_error(404)
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
            results = json.loads(self.rfile.read(content_length))
            if not isinstance(results, list):
                raise ValueError("Results must be a JSON array.")

            previous_results = self._load_results()
            with open(RESULTS_PATH, "w", encoding="utf-8") as results_file:
                json.dump(results, results_file, indent=2)
                results_file.write("\n")
            self._delete_removed_screenshots(previous_results, results)
            self._send_json({"ok": True})
        except (OSError, ValueError, json.JSONDecodeError) as error:
            self._send_json({"ok": False, "error": str(error)}, status=400)

    def _load_results(self):
        try:
            with open(RESULTS_PATH, "r", encoding="utf-8-sig") as results_file:
                results = json.load(results_file)
            return results if isinstance(results, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    @staticmethod
    def _screenshot_paths(results):
        return {
            os.path.realpath(os.path.join(PROJECT_ROOT, result["screenshot"]))
            for result in results
            if isinstance(result, dict) and result.get("screenshot")
        }

    def _delete_removed_screenshots(self, previous_results, current_results):
        current_paths = self._screenshot_paths(current_results)
        for screenshot_path in self._screenshot_paths(previous_results) - current_paths:
            if os.path.commonpath([SCREENSHOTS_DIR, screenshot_path]) != SCREENSHOTS_DIR:
                continue
            try:
                os.remove(screenshot_path)
            except FileNotFoundError:
                pass

    def _send_json(self, payload, status=200):
        response = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(response)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8767), ReportHandler)
    print("Report available at http://127.0.0.1:8767/report.html")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nReport server stopped.")
    finally:
        server.server_close()
