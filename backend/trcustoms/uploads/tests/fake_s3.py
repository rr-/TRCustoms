"""A minimal in-memory stand-in for the S3 client used by presigned uploads."""

import hashlib
import io
import re

from botocore.exceptions import ClientError
from botocore.response import StreamingBody

RANGE_RE = re.compile(r"bytes=(?P<start>\d+)-(?P<end>\d+)")


class FakeS3Client:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def generate_presigned_url(self, ClientMethod, ExpiresIn, Params) -> str:
        return f"https://bucket.example/{Params['Key']}?signed=1"

    def _get(self, key: str) -> bytes:
        if key not in self.objects:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "Not Found"}},
                "HeadObject",
            )
        return self.objects[key]

    def head_object(self, Bucket, Key) -> dict:
        data = self._get(Key)
        return {
            "ContentLength": len(data),
            "ETag": f'"{hashlib.md5(data).hexdigest()}"',
        }

    def get_object(self, Bucket, Key, Range=None) -> dict:
        data = self._get(Key)
        if Range and (match := RANGE_RE.match(Range)):
            start = int(match.group("start"))
            data = data[start : int(match.group("end")) + 1]
        # the real body, whose "with" hands out the raw urllib3 stream
        return {"Body": StreamingBody(io.BytesIO(data), len(data))}

    def delete_object(self, Bucket, Key) -> dict:
        self.objects.pop(Key, None)
        return {}
