import http.server
import urllib.request
import urllib.parse
import http.client
import os

PORT = 3000

class ProxyHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path == '/proxy':
            self.handle_drive_proxy()
        elif parsed_url.path.startswith('/gemini'):
            self.handle_gemini_proxy('GET')
        else:
            super().do_GET()

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        if parsed_url.path.startswith('/gemini'):
            self.handle_gemini_proxy('POST')
        else:
            self.send_error(404, "Not Found")

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, PUT")
        self.end_headers()

    def handle_drive_proxy(self):
        parsed_url = urllib.parse.urlparse(self.path)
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

    def handle_gemini_proxy(self, method):
        parsed_url = urllib.parse.urlparse(self.path)
        rel_path = parsed_url.path[len('/gemini'):]
        
        headers = {}
        for key in self.headers:
            if key.lower() not in ['host', 'origin', 'referer']:
                headers[key] = self.headers[key]
                
        try:
            conn = http.client.HTTPSConnection("generativelanguage.googleapis.com")
            path_with_query = rel_path + (f"?{parsed_url.query}" if parsed_url.query else "")
            
            conn.putrequest(method, path_with_query)
            for key, val in headers.items():
                conn.putheader(key, val)
            conn.endheaders()
            
            # Stream request body
            content_length = int(self.headers.get('Content-Length', 0))
            remaining = content_length
            while remaining > 0:
                chunk = self.rfile.read(min(remaining, 64 * 1024))
                if not chunk:
                    break
                conn.send(chunk)
                remaining -= len(chunk)
                
            response = conn.getresponse()
            
            # Send response headers
            self.send_response(response.status)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS, PUT")
            
            for key, val in response.getheaders():
                # Rewrite the resumable upload URL to route subsequent chunks through proxy
                if key.lower() == 'x-goog-upload-url':
                    val = val.replace('https://generativelanguage.googleapis.com', 'http://localhost:3000/gemini')
                if key.lower() not in ['access-control-allow-origin', 'server', 'date']:
                    self.send_header(key, val)
            self.end_headers()
            
            # Stream response body
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
                
            conn.close()
        except Exception as e:
            self.send_error(500, str(e))

if __name__ == '__main__':
    print(f"Starting Quality Check Local Server on http://localhost:{PORT}")
    server = http.server.HTTPServer(('', PORT), ProxyHandler)
    server.serve_forever()
