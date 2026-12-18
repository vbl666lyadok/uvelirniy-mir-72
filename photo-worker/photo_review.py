"""A reviewed cutout is bound to both the processing signature and exact output bytes."""
import hashlib


def approved(name, record, policy, output):
    if not policy.get('require_review', False):
        return True
    review = policy.get('approved_cutouts', {}).get(name, {})
    path = output / record['file']
    return (review.get('signature') == record['signature'] and path.is_file()
            and review.get('output_sha256') == hashlib.sha256(path.read_bytes()).hexdigest())
