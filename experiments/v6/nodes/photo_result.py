import json


def main(selected: str, status: int, headers: dict, backup_status: int, backup_headers: dict) -> dict:
    photo = json.loads(selected)

    def valid(url, code, response_headers):
        normalized = {str(k).lower(): str(v).lower() for k, v in (response_headers or {}).items()}
        return bool(url) and code in (200, 206) and normalized.get('content-type', '').startswith('image/')

    photo['ok'] = valid(photo['url'], status, headers)
    photo['backup_ok'] = valid(photo['backup_url'], backup_status, backup_headers)
    photo['status'] = status
    if not photo['ok'] and photo['backup_ok']:
        photo['url'] = photo['backup_url']
        photo['description'] = photo['backup_description']
        photo['ok'] = True
    return dict(result=photo)
