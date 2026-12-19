#!/usr/bin/env python3
# TRAAPA - téléchargement avec reprise d'une image Docker Hub (bibliothèque standard uniquement)
# Usage : python3 pull_resume.py vxcontrol/kali-linux latest ~/kali-image
import hashlib, json, os, socket, sys, time, urllib.request, urllib.error

REPO, TAG, OUT = sys.argv[1], sys.argv[2], os.path.expanduser(sys.argv[3])
REG = os.environ.get("REG", "https://registry-1.docker.io")
AUTH = os.environ.get("AUTH", "https://auth.docker.io/token?service=registry.docker.io&scope=repository:%s:pull")
socket.setdefaulttimeout(int(os.environ.get("TIMEOUT", "60")))  # une connexion muette 60 s = connexion bloquée -> reprise
ACC = ", ".join(["application/vnd.docker.distribution.manifest.list.v2+json",
                 "application/vnd.oci.image.index.v1+json",
                 "application/vnd.docker.distribution.manifest.v2+json",
                 "application/vnd.oci.image.manifest.v1+json"])

def log(m): print(time.strftime("%H:%M:%S", time.gmtime()) + " UTC  " + m, flush=True)

def token():
    with urllib.request.urlopen(AUTH % REPO) as r:
        return json.load(r)["token"]

def get(path, accept=None, rng=None):
    req = urllib.request.Request(REG + path)
    req.add_unredirected_header("Authorization", "Bearer " + token())  # pas transmis au CDN
    if accept: req.add_header("Accept", accept)
    if rng is not None: req.add_header("Range", "bytes=%d-" % rng)
    return urllib.request.urlopen(req)

def manifest():
    with get("/v2/%s/manifests/%s" % (REPO, TAG), ACC) as r:
        m = json.load(r)
    if "manifests" in m:  # liste multi-architecture -> linux/amd64
        d = [x for x in m["manifests"] if x.get("platform", {}).get("architecture") == "amd64"
             and x.get("platform", {}).get("os") == "linux"][0]["digest"]
        with get("/v2/%s/manifests/%s" % (REPO, d), ACC) as r:
            m = json.load(r)
    return m

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(8 << 20), b""): h.update(b)
    return "sha256:" + h.hexdigest()

def blob(digest, size, path):
    while True:
        have = os.path.getsize(path) if os.path.exists(path) else 0
        if have == size:
            if sha(path) == digest: return
            log("empreinte incorrecte, nouveau téléchargement de " + digest[7:19]); os.remove(path); continue
        try:
            with get("/v2/%s/blobs/%s" % (REPO, digest), rng=have) as r:
                if r.status != 206 and have:  # le serveur ignore la reprise
                    have = 0; open(path, "wb").close()
                with open(path, "ab") as f:
                    last = time.time(); start = have
                    while True:
                        b = r.read(1 << 20)
                        if not b: break
                        f.write(b); have += len(b)
                        if time.time() - last > 15:
                            log("%s  %6.0f / %6.0f Mo" % (digest[7:19], have / 1048576, size / 1048576)); last = time.time()
        except (OSError, urllib.error.URLError) as e:
            log("connexion interrompue (%s) -> reprise dans 5 s à %.0f Mo" % (type(e).__name__, have / 1048576)); time.sleep(5)

os.makedirs(OUT, exist_ok=True)
m = manifest()
cfg = m["config"]; layers = m["layers"]
total = sum(l["size"] for l in layers)
log("%d couches, %.2f Go au total" % (len(layers), total / 1073741824))
blob(cfg["digest"], cfg["size"], os.path.join(OUT, cfg["digest"][7:] + ".json"))
names = []
for i, l in enumerate(layers, 1):
    n = l["digest"][7:] + ".tar"; names.append(n)
    log("couche %d/%d  %s  %.0f Mo" % (i, len(layers), l["digest"][7:19], l["size"] / 1048576))
    blob(l["digest"], l["size"], os.path.join(OUT, n))
with open(os.path.join(OUT, "manifest.json"), "w") as f:
    json.dump([{"Config": cfg["digest"][7:] + ".json", "RepoTags": ["%s:%s" % (REPO, TAG)], "Layers": names}], f)
log("TERMINE : toutes les couches sont téléchargées et vérifiées (SHA-256).")
