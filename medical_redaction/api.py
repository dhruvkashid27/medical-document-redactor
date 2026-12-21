"""Local WSGI REST adapter. One OCR engine per single-threaded worker."""
from functools import lru_cache
from importlib.resources import files
from wsgiref.simple_server import make_server

from medical_redaction.pdf_redactor import PdfRedactor
from medical_redaction.redactor import PngRedactor


@lru_cache(maxsize=1)
def engine():
    return PngRedactor()


def application(env, start_response):
    def respond(status, body, media="text/plain"):
        start_response(status, [("Content-Type", media), ("Cache-Control", "no-store"),
                                ("Content-Length", str(len(body)))])
        return [body]

    route = env["PATH_INFO"]
    if route == "/" and env["REQUEST_METHOD"] == "GET":
        page = files("medical_redaction").joinpath("client.html").read_bytes()
        return respond("200 OK", page, "text/html; charset=utf-8")
    if route not in ("/v1/redact", "/v1/verify", "/v1/scan"):
        return respond("404 Not Found", b"Unknown route")
    if env["REQUEST_METHOD"] != "POST":
        return respond("405 Method Not Allowed", b"Use POST")
    mode = route.split("/")[-1]
    media = env.get("CONTENT_TYPE", "").partition(";")[0].lower()
    if media != "application/pdf" and (media != "image/png" or mode == "verify"):
        return respond("415 Unsupported Media Type", b"Expected PDF or supported PNG")
    try:
        size = int(env.get("CONTENT_LENGTH") or 0)
        if size <= 0:
            return respond("411 Length Required", b"Supply Content-Length")
        if size > 10 * 1024 * 1024:
            return respond("413 Payload Too Large", b"Maximum 10 MiB")
        data = env["wsgi.input"].read(size)
        if len(data) != size:
            return respond("400 Bad Request", b"Incomplete body")
        worker = engine()
        if media == "application/pdf":
            result = PdfRedactor(worker).process(data, mode=mode)
        else:
            transform = worker.scan if mode == "scan" else worker.redact_phi
            result = transform(data)
    except (ValueError, SyntaxError, OSError):
        return respond("422 Unprocessable Entity", b"Review input or use manual CLI boxes")
    return respond("200 OK", result, media)


if __name__ == "__main__":
    with make_server("127.0.0.1", 8000, application) as server:
        server.serve_forever()
