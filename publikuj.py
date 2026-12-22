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
RAWP = f"https://raw.githubusercontent.com/{REPO}/main/posty/"
OD = os.environ.get("OD") or ""  # próba tylko od tej daty (RRRR-MM-DD)
SPRAWDZ = os.environ.get("SPRAWDZ") == "1"  # próba: tworzy kontenery postów, nic nie publikuje
KONTA = {
    "bukomat": (os.environ.get("IG_BUKOMAT"), os.environ.get("TOKEN_BUKOMAT")),
    "mrs": (os.environ.get("IG_MRS"), os.environ.get("TOKEN_MRS")),
}
FB = {"bukomat": os.environ.get("FB_BUKOMAT"), "mrs": os.environ.get("FB_MRS")}
LOG = "opublikowane.txt"
CZEKAJ = timedelta(hours=5)  # GitHub odpala rzadko: uruchomienie czeka na wpis z najbliższych 5 h
OKNO = timedelta(hours=12)  # starsze zaległe story pomijamy


def api(path, **params):
    data = urllib.parse.urlencode(params).encode()
    try:
        with urllib.request.urlopen(GRAPH + path, data=data, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode(errors="replace")) from None


def status(cid, token):
    q = urllib.parse.urlencode({"fields": "status_code", "access_token": token})
    try:
        with urllib.request.urlopen(f"{GRAPH}/{cid}?{q}", timeout=60) as r:
            return json.load(r).get("status_code")
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode(errors="replace")) from None


def czekaj(cid, token, plik, prob=60, co=5):
    for _ in range(prob):
        s = status(cid, token)
        if s == "FINISHED":
            return
        if s == "ERROR":
            raise RuntimeError("Instagram odrzucił plik " + plik)
        time.sleep(co)
    raise RuntimeError("Instagram nie przetworzył pliku na czas: " + plik)


def kontener(ig, token, collab, **params):
    """Tworzy post; gdy zaproszenie współautora się nie uda, publikuje bez niego."""
    if collab:
        try:
            return api(f"/{ig}/media", collaborators=json.dumps([collab]), access_token=token, **params)["id"]
        except RuntimeError as e:
            print("UWAGA: bez współautora", collab, e)
    return api(f"/{ig}/media", access_token=token, **params)["id"]


def post(konto, typ, plik, collab=""):
    """Reels (plik .mp4) albo karuzela (folder posty/<plik>/1.jpg, 2.jpg…); opis z posty/<data>-<typ>.txt lub <plik>.txt."""
    ig, token = KONTA[konto]
    if not ig or not token:
        raise RuntimeError(f"brak klucza dla konta {konto}")
    opis_plik = os.path.join("posty", os.path.splitext(plik)[0] + ".txt")
    if not os.path.exists(opis_plik):
        opis_plik = os.path.join("posty", plik[:10] + "-" + typ + ".txt")
    opis = open(opis_plik, encoding="utf-8").read().strip()
    if typ == "reels":
        cid = kontener(ig, token, collab, media_type="REELS", video_url=RAWP + urllib.parse.quote(plik),
                       caption=opis, share_to_feed="true")
        czekaj(cid, token, plik)
    elif typ == "grafika":  # jedno zdjęcie: posty/<plik>/1.jpg
        cid = kontener(ig, token, collab, image_url=RAWP + urllib.parse.quote(f"{plik}/1.jpg"), caption=opis)
        czekaj(cid, token, plik, prob=20, co=3)
    elif typ == "karuzela":
        zdj = sorted((f for f in os.listdir(os.path.join("posty", plik)) if f.lower().endswith(".jpg")),
                     key=lambda f: int(os.path.splitext(f)[0]))
        dzieci = []
        for z in zdj:
            c = api(f"/{ig}/media", image_url=RAWP + urllib.parse.quote(f"{plik}/{z}"),
                    is_carousel_item="true", access_token=token)["id"]
            czekaj(c, token, z, prob=20, co=3)
            dzieci.append(c)
        cid = kontener(ig, token, collab, media_type="CAROUSEL", children=",".join(dzieci), caption=opis)
        czekaj(cid, token, plik, prob=20, co=3)
    else:
        raise RuntimeError("nieznany typ " + typ)
    if SPRAWDZ:
        return "PRÓBA-OK " + cid
    return api(f"/{ig}/media_publish", creation_id=cid, access_token=token)["id"]


def opis_fb(opis):
    """Na FB: link zamiast „link w bio” i 4 hashtagi."""
    linie = opis.splitlines()
    tagi = [l for l in linie if l.startswith("#")]
    tekst = "\n".join(l for l in linie if not l.startswith("#")).strip()
    tekst = tekst.replace("Demo 1 klik – link w bio.", "Demo 1 klik: https://bukomat.com/demo/")
    tekst = tekst.replace("Link w bio.", "https://bukomat.com")
    if tagi:
        tekst += "\n\n" + " ".join(tagi[0].split()[:4])
    return tekst


def post_fb(konto, typ, plik):
    """Ten sam post na stronie na Facebooku (wideo albo kilka zdjęć w jednym poście)."""
    strona, token = FB.get(konto), KONTA[konto][1]
    if not strona:
        raise RuntimeError(f"brak FB_{konto.upper()}")
    opis_plik = os.path.join("posty", os.path.splitext(plik)[0] + ".txt")
    if not os.path.exists(opis_plik):
        opis_plik = os.path.join("posty", plik[:10] + "-" + typ + ".txt")
    opis = opis_fb(open(opis_plik, encoding="utf-8").read().strip())
    if SPRAWDZ:
        q = urllib.parse.urlencode({"fields": "name", "access_token": token})
        try:
            with urllib.request.urlopen(f"{GRAPH}/{strona}?{q}", timeout=60) as r:
                s = json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(e.read().decode(errors="replace")) from None
        return f"PRÓBA-FB strona {s.get('name')}"
    if typ == "reels":
        return api(f"/{strona}/videos", file_url=RAWP + urllib.parse.quote(plik),
                   description=opis, access_token=token)["id"]
    zdj = sorted((f for f in os.listdir(os.path.join("posty", plik)) if f.lower().endswith(".jpg")),
                 key=lambda f: int(os.path.splitext(f)[0]))
    ids = [api(f"/{strona}/photos", url=RAWP + urllib.parse.quote(f"{plik}/{z}"),
               published="false", access_token=token)["id"] for z in zdj]
    params = {"message": opis, "access_token": token}
    for i, x in enumerate(ids):
        params[f"attached_media[{i}]"] = json.dumps({"media_fbid": x})
    return api(f"/{strona}/feed", **params)["id"]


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


def zaczekaj():
    """Śpi do najbliższego wpisu, jeśli wypada w ciągu CZEKAJ."""
    teraz, nast = datetime.now(ZoneInfo("Europe/Warsaw")), []
    for plik in ("harmonogram.csv", "posty.csv"):
        if os.path.exists(plik):
            with open(plik, encoding="utf-8") as f:
                for w in csv.DictReader(f, delimiter=";"):
                    k = datetime.strptime(w["data"] + " " + w["godzina"], "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Europe/Warsaw"))
                    if teraz < k <= teraz + CZEKAJ:
                        nast.append(k)
    if nast:
        print("Czekam do", min(nast), flush=True)
        time.sleep((min(nast) - teraz).total_seconds() + 5)


def main():
    if not SPRAWDZ:
        zaczekaj()
    teraz = datetime.now(ZoneInfo("Europe/Warsaw"))
    zrobione = set(open(LOG, encoding="utf-8").read().split()) if os.path.exists(LOG) else set()
    bledy = 0
    with open("harmonogram.csv", encoding="utf-8") as f:
        for w in csv.DictReader(f, delimiter=";"):
            kiedy = datetime.strptime(w["data"] + " " + w["godzina"], "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Europe/Warsaw"))
            if SPRAWDZ or not (kiedy <= teraz < kiedy + OKNO):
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
    if os.path.exists("posty.csv"):
        with open("posty.csv", encoding="utf-8") as f:
            for w in csv.DictReader(f, delimiter=";"):
                kiedy = datetime.strptime(w["data"] + " " + w["godzina"], "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo("Europe/Warsaw"))
                if not SPRAWDZ and not (kiedy <= teraz < kiedy + OKNO):
                    continue
                if SPRAWDZ and (kiedy < teraz or w["data"] < OD):
                    continue
                for konto in w["konta"].split("+"):
                    klucz = f"POST_{w['data']}_{w['godzina']}_{w['plik']}_{konto}"
                    if klucz in zrobione:
                        continue
                    try:
                        if konto.startswith("fb-"):
                            pid = post_fb(konto[3:], w["typ"], w["plik"])
                        else:
                            pid = post(konto, w["typ"], w["plik"], w.get("collab") or "")
                        print("OK", klucz, pid)
                        if not SPRAWDZ:
                            with open(LOG, "a", encoding="utf-8") as lg:
                                lg.write(klucz + "\n")
                    except Exception as e:
                        bledy += 1
                        print("BŁĄD", klucz, e)
    sys.exit(1 if bledy else 0)


if __name__ == "__main__":
    main()
