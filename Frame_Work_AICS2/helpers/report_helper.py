import json
import os
from datetime import datetime

from PIL import ImageGrab


class TestReport:
    def __init__(self, root_dir=None):
        project_root = os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        )
        self.root_dir = root_dir or os.path.join(project_root, "AICS2 TEST REPORT")
        self.data_path = os.path.join(self.root_dir, "test_results.json")
        self.screenshots_dir = os.path.join(self.root_dir, "Screenshots")

    def capture_window(self, window, test_name):
        os.makedirs(self.screenshots_dir, exist_ok=True)

        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
        safe_name = "".join(
            character if character.isalnum() or character in "-_" else "_"
            for character in test_name
        ).strip("_") or "test"
        screenshot_name = f"{safe_name}_{timestamp}.png"
        screenshot_path = os.path.join(self.screenshots_dir, screenshot_name)

        window_rect = window.rectangle()
        ImageGrab.grab(
            bbox=(window_rect.left, window_rect.top, window_rect.right, window_rect.bottom)
        ).save(screenshot_path)
        return os.path.relpath(screenshot_path, self.root_dir).replace(os.sep, "/")

    def add_result(
        self, name, passed, output="", remarks="", screenshot_path=None,
        expected_output="", test_case_id="",
    ):
        result = {
            "test_case_id": test_case_id,
            "name": name,
            "expected_output": expected_output,
            "status": "PASS" if passed else "FAIL",
            "output": output,
            "remarks": remarks,
            "screenshot": screenshot_path,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        self._append_result(result)

    def _append_result(self, result):
        os.makedirs(self.root_dir, exist_ok=True)
        serialized_result = json.dumps(result, ensure_ascii=False, indent=2)

        if not os.path.exists(self.data_path):
            with open(self.data_path, "w", encoding="utf-8") as data_file:
                data_file.write("[\n  ")
                data_file.write(serialized_result.replace("\n", "\n  "))
                data_file.write("\n]\n")
            return

        with open(self.data_path, "r+b") as data_file:
            data_file.seek(0, os.SEEK_END)
            end_position = data_file.tell()
            position = end_position
            while position:
                position -= 1
                data_file.seek(position)
                if data_file.read(1) not in b" \t\r\n":
                    break
            else:
                raise ValueError("Results file is empty and cannot be appended.")

            data_file.seek(position)
            if data_file.read(1) != b"]":
                raise ValueError("Results file must contain a valid JSON array.")

            data_file.seek(0)
            prefix = data_file.read(3)
            if prefix != b"\xef\xbb\xbf":
                data_file.seek(0)
            first_character = data_file.read(1)
            while first_character and first_character in b" \t\r\n":
                first_character = data_file.read(1)
            if first_character != b"[":
                raise ValueError("Results file must contain a valid JSON array.")

            array_content_position = data_file.tell()
            data_file.seek(array_content_position)
            while True:
                character = data_file.read(1)
                if not character or character not in b" \t\r\n":
                    break
            if not character:
                raise ValueError("Results file contains an incomplete JSON array.")
            is_empty = character == b"]"

            data_file.seek(position)
            data_file.truncate()
            if not is_empty:
                data_file.write(b",\n  ")
            else:
                data_file.write(b"\n  ")
            data_file.write(serialized_result.encode("utf-8").replace(b"\n", b"\n  "))
            data_file.write(b"\n]\n")
