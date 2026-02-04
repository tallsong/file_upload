import os
from flask import Flask, request, jsonify

app = Flask(__name__)

class UploadManager:
    def __init__(self, base_path):
        self.base_path = os.path.abspath(base_path)
        if not os.path.exists(self.base_path):
            try:
                os.makedirs(self.base_path)
            except OSError:
                pass # Will fail later if not writable

    def resolve_path(self, dest_path):
        # Treat dest_path as relative to base_path
        # Strip leading slashes to prevent absolute path misuse
        while dest_path.startswith('/') or dest_path.startswith('\\'):
            dest_path = dest_path[1:]

        full_path = os.path.abspath(os.path.join(self.base_path, dest_path))

        if not full_path.startswith(self.base_path):
             raise ValueError("Security violation: Path traversal detected")

        return full_path

    def get_partial_path(self, full_path):
        return full_path + ".part"

    def init_upload(self, dest_path):
        try:
            full_path = self.resolve_path(dest_path)
        except ValueError as e:
            return None, str(e)

        directory = os.path.dirname(full_path)
        if not os.path.exists(directory):
            try:
                os.makedirs(directory)
            except OSError as e:
                return None, f"Failed to create directory: {e}"

        partial_path = self.get_partial_path(full_path)
        offset = 0
        if os.path.exists(partial_path):
            offset = os.path.getsize(partial_path)

        return {"offset": offset, "upload_id": dest_path}, None

    def receive_chunk(self, dest_path, offset, chunk_data):
        try:
            full_path = self.resolve_path(dest_path)
        except ValueError as e:
            return str(e)

        try:
            offset = int(offset)
        except (ValueError, TypeError):
            return "Invalid offset format"

        partial_path = self.get_partial_path(full_path)

        current_size = 0
        if os.path.exists(partial_path):
            current_size = os.path.getsize(partial_path)

        if offset == 0:
            mode = 'wb'
        elif offset == current_size:
            mode = 'ab'
        elif offset < current_size:
            mode = 'r+b'
        else:
            return f"Invalid offset: {offset}. Current size: {current_size}"

        try:
            if mode == 'wb':
                with open(partial_path, 'wb') as f:
                    f.write(chunk_data)
            elif mode == 'ab':
                with open(partial_path, 'ab') as f:
                    f.write(chunk_data)
            elif mode == 'r+b':
                with open(partial_path, 'r+b') as f:
                    f.seek(offset)
                    f.write(chunk_data)
                    f.truncate()
        except Exception as e:
            return str(e)

        return None

    def complete_upload(self, dest_path):
        try:
            full_path = self.resolve_path(dest_path)
        except ValueError as e:
            return str(e)

        partial_path = self.get_partial_path(full_path)
        if not os.path.exists(partial_path):
             return "Upload data not found"

        try:
            if os.path.exists(full_path):
                os.remove(full_path)
            os.rename(partial_path, full_path)
        except Exception as e:
            return str(e)

        return None

# Initialize with environment variable or default
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "./uploads")
manager = UploadManager(UPLOAD_DIR)

@app.route('/upload/init', methods=['POST'])
def upload_init():
    data = request.json
    dest_path = data.get('destination_path')
    if not dest_path:
        return jsonify({"error": "destination_path required"}), 400

    res, error = manager.init_upload(dest_path)
    if error:
        # Return 403 for security violation, 500 for others?
        # Keeping it simple for now.
        status = 403 if "Security" in error else 500
        return jsonify({"error": error}), status

    return jsonify(res)

@app.route('/upload/chunk', methods=['POST'])
def upload_chunk():
    upload_id = request.form.get('upload_id')
    offset = request.form.get('offset')
    chunk = request.files.get('chunk_data')

    if not upload_id or offset is None or not chunk:
        return jsonify({"error": "Missing arguments"}), 400

    chunk_bytes = chunk.read()
    error = manager.receive_chunk(upload_id, offset, chunk_bytes)

    if error:
        return jsonify({"error": error}), 400

    return jsonify({"status": "success"})

@app.route('/upload/complete', methods=['POST'])
def upload_complete():
    data = request.json
    upload_id = data.get('upload_id')

    if not upload_id:
        return jsonify({"error": "upload_id required"}), 400

    error = manager.complete_upload(upload_id)
    if error:
         return jsonify({"error": error}), 500

    return jsonify({"status": "completed", "path": upload_id})

if __name__ == '__main__':
    app.run(debug=True, port=5000)
