"""Publikuje story na Instagramie wg harmonogram.csv (uruchamiane przez GitHub Actions).

harmonogram.csv:  data;godzina;plik;konta
  2026-12-15;09:00;d1-1.jpg;bukomat+mrs
Godzina wg czasu polskiego. Plik leży w folderze story/.
Opublikowane wpisy trafiają do opublikowane.txt (żeby nic nie poszło dwa razy).
"""
import csv, json, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

GRAPH = "https://graph.facebook.com/" + os.environ.get("GRAPH_VER", "v23.0")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
RAW = f"https://raw.githubusercontent.com/{REPO}/main/story/"
KONTA = {
    "bukomat": (os.environ.get("IG_BUKOMAT"), os.environ.get("TOKEN_BUKOMAT")),
    "mrs": (os.environ.get("IG_MRS"), os.environ.get("TOKEN_MRS")),
}
LOG = "opublikowane.txt"
OKNO = timedelta(hours=6)  # starsze zaległe story pomijamy


def api(path, **params):
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen(GRAPH + path, data=data, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode(errors="replace")) from None


def status(cid, token):
    q = urllib.parse.urlencode({"fields": "status_code", "access_token": token})
    with urllib.request.urlopen(f"{GRAPH}/{cid}?{q}", timeout=60) as r:
        return json.load(r).get("status_code")


def publikuj(konto, plik):
    ig, token = KONTA[konto]
    if not ig or not token:
        raise RuntimeError(f"brak klucza dla konta {konto}")
    cid = api(f"/{ig}/media", image_url=RAW + urllib.parse.quote(plik),
              media_type="STORIES", access_token=token)["id"]
    for _ in range(20):
        s = status(cid, token)
        if s == "FINISHED":
            break
        if s == "ERROR":
            raise RuntimeError("Instagram odrzucił plik " + plik)
        time.sleep(3)
    return api(f"/{ig}/media_publish", creation_id=cid, access_token=token)["id"]


def main():
    teraz = datetime.now(ZoneInfo("Europe/Warsaw"))
    zrobione = set(open(LOG, encoding="utf-8").read().split()) if os.path.exists(LOG) else set()
    bledy = 0
    with open("harmonogram.csv", encoding="utf-8") as f:
        for w in csv.DictReader(f, delimiter=";"):
            kiedy = datetime.strptime(w["data"] + " " + w["godzina"], "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Europe/Warsaw"))
            if not (kiedy <= teraz < kiedy + OKNO):
                continue
            for konto in w["konta"].split("+"):
                klucz = f"{w['data']}_{w['godzina']}_{w['plik']}_{konto}"
                if klucz in zrobione:
                    continue
                try:
                    pid = publikuj(konto, w["plik"])
                    print("OK", klucz, pid)
                    with open(LOG, "a", encoding="utf-8") as lg:
                        lg.write(klucz + "\n")
                except Exception as e:
                    bledy += 1
                    print("BŁĄD", klucz, e)
    sys.exit(1 if bledy else 0)


if __name__ == "__main__":
    main()
