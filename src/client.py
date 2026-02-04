import os
import requests
import sys

def upload_file(source_path, destination_path, server_url, chunk_size=1024*1024):
    """
    Uploads a file to the server using chunked upload and resumption.

    :param source_path: Path to the local file.
    :param destination_path: Path where the file should be saved on the server.
    :param server_url: Base URL of the service (e.g., http://localhost:5000).
    :param chunk_size: Size of chunks in bytes.
    """

    if not os.path.exists(source_path):
        raise FileNotFoundError(f"Source file {source_path} not found")

    file_size = os.path.getsize(source_path)

    # 1. Initiate upload
    init_url = f"{server_url}/upload/init"
    try:
        response = requests.post(init_url, json={"destination_path": destination_path})
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as e:
        print(f"Failed to initiate upload: {e}")
        if response.content:
            print(f"Server response: {response.content}")
        raise

    upload_id = data['upload_id']
    offset = data['offset']

    print(f"Starting upload for {source_path} -> {destination_path}")
    print(f"Upload ID: {upload_id}, Resuming from offset: {offset}")

    with open(source_path, 'rb') as f:
        f.seek(offset)

        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break

            chunk_url = f"{server_url}/upload/chunk"
            files = {
                'chunk_data': ('blob', chunk, 'application/octet-stream')
            }
            data = {
                'upload_id': upload_id,
                'offset': offset
            }

            try:
                r = requests.post(chunk_url, files=files, data=data)
                r.raise_for_status()
            except requests.RequestException as e:
                print(f"Failed to upload chunk at offset {offset}: {e}")
                if r.content:
                     print(f"Server response: {r.content}")
                raise

            offset += len(chunk)
            print(f"Uploaded chunk. New offset: {offset}/{file_size}")

    # 3. Complete upload
    complete_url = f"{server_url}/upload/complete"
    try:
        response = requests.post(complete_url, json={"upload_id": upload_id})
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"Failed to complete upload: {e}")
        raise

    print("Upload completed successfully.")
    return response.json()

if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(f"Usage: {sys.argv[0]} <source> <dest> <url>")
        sys.exit(1)

    upload_file(sys.argv[1], sys.argv[2], sys.argv[3])
