from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadhandler import StopUpload, TemporaryFileUploadHandler


class BoundedUploadHandler(TemporaryFileUploadHandler):
    def receive_data_chunk(self, raw_data, start):
        if start + len(raw_data) > settings.MAX_ARCHIVE_BYTES:
            self.request.archive_too_large = True
            raise StopUpload(connection_reset=False)
        return super().receive_data_chunk(raw_data, start)


def archive_storage():
    return FileSystemStorage(
        location=settings.ARCHIVE_ROOT,
        file_permissions_mode=0o600,
        directory_permissions_mode=0o700,
    )
