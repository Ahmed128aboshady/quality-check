import http.server
import urllib.request
import urllib.parse
import os

PORT = 3000

class ProxyHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == '/proxy':
            query = urllib.parse.parse_qs(parsed_url.query)
            action = query.get('action', ['media'])[0]
            file_id = query.get('fileId', [None])[0]
            token = query.get('token', [None])[0]
            byte_range = query.get('range', [None])[0]
            
            if not file_id or not token:
                self.send_error(400, "Missing fileId or token")
                return
                
            if action == 'metadata':
                url = f"https://www.googleapis.com/drive/v3/files/{file_id}?fields=name,size,mimeType"
            else:
                url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
                
            headers = {
                "Authorization": f"Bearer {token}"
            }
            if byte_range and action == 'media':
                headers["Range"] = f"bytes={byte_range}"
                
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req) as response:
                    self.send_response(response.status)
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Headers", "*")
                    self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                    
                    for key, val in response.getheaders():
                        if key.lower() not in ['access-control-allow-origin', 'server', 'date']:
                            self.send_header(key, val)
                    self.end_headers()
                    
                    # Stream response in chunks
                    while True:
                        chunk = response.read(64 * 1024)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
            except urllib.error.HTTPError as e:
                self.send_response(e.code)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(e.read())
            except Exception as e:
                self.send_error(500, str(e))
            return
            
        super().do_GET()

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

if __name__ == '__main__':
    print(f"Starting Quality Check Local Server on http://localhost:{PORT}")
    server = http.server.HTTPServer(('', PORT), ProxyHandler)
    server.serve_forever()
