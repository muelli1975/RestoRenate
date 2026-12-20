"""Transfer known missing files while reading complete local files for verification."""
from concurrent.futures import ThreadPoolExecutor


def prepare_transfers(setup, specs, missing):
    by_path = {item['path']: item for item in specs if item}
    transfers = [spec for key, spec in by_path.items() if key in missing]
    if not transfers:
        return
    local = [spec for key, spec in by_path.items() if key not in missing and not setup.valid(spec)]

    def verify():
        verified = []
        for spec in local:
            setup.check()
            path = setup.root / spec['path']
            if not path.is_file():
                continue
            stat = path.stat()
            if stat.st_size != spec['size']:
                continue
            value, count = setup.digest(path, spec)
            if count == spec['size'] and value.hexdigest() == spec['sha256']:
                verified.append((path, stat, spec))
        return verified

    with ThreadPoolExecutor(max_workers=1) as pool:
        checking = pool.submit(verify)
        for spec in transfers:
            setup.check()
            setup.download(spec)
        for path, before, spec in checking.result():
            setup.check()
            try:
                after = path.stat()
            except FileNotFoundError:
                continue
            if (after.st_ino, after.st_size, after.st_ctime_ns, after.st_mtime_ns) == (
                    before.st_ino, before.st_size, before.st_ctime_ns, before.st_mtime_ns):
                setup.mark(spec)
