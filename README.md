# Pörssisähkövahti – Automaattinen hintaseuranta Discordiin

Pythonilla toteutettu automaatioskripti, joka hakee päivittäin Suomen pörssisähkön hinnat avoimesta rajapinnasta, analysoi päivän hintavaihtelut ja lähettää selkeän yhteenvedon Discord-kanavalle. Skripti toimii täysin pilvessä **GitHub Actions** -ajastuksen avulla ilman omaa palvelinta.

## Esimerkki Discord-viestistä

![Pörssisähkövahdin lähettämä hintakatsaus Discordissa](esimerkki.png)

## Ominaisuudet

* **Varttihintojen yhdistäminen:** Hakee `porssisahko.net`-rajapinnan (v2) 15 minuutin tarkkuudella ilmoitetut hinnat ja laskee niistä tuntikeskiarvot Suomen aikavyöhykkeessä (`Europe/Helsinki`).
* **Päivän tilastot ja hintajaksot:** Laskee päivän keskihinnan (sis. alv 25,5 %), halvimman ja kalleimman yksittäisen tunnin sekä liukuvalla keskiarvolla päivän halvimman ja kalleimman yhtäjaksoisen **3 tunnin jakson**.
* **Historiatallennus, viikko- ja vuosivertailu:** Tallentaa päivittäiset keski- ja äärihinnat `historia.csv`-tiedostoon, vertaa kuluvan päivän hintatasoa edellisen 7 päivän keskiarvoon sekä vertaa edellisen 7 päivän keskihintaa vuoden takaiseen vastaavaan jaksoon.
* **Värikoodattu Discord-viesti:** Muotoilee tulokset Discord Embed -kortiksi, jonka sivupalkin väri vaihtuu päivän keskihinnan mukaan (vihreä alle 5 snt/kWh, keltainen 5–15 snt/kWh, punainen yli 15 snt/kWh).
* **Täysin automatisoitu pilviajo:** GitHub Actions suorittaa skriptin joka aamu klo 06.00 (UTC+2) ja tallentaa päivittyneen `historia.csv`-tiedoston automaattisesti takaisin repositorioon.

## Projektin rakenne

```text
├── .github/workflows/
│   └── sahkovahti.yml   # GitHub Actions -ajastus ja historiatiedoston automaattitallennus
├── main.py              # Varsinainen sovelluslogiikka (API-haku, laskenta, CSV ja Discord)
├── historia.csv         # Ajokertojen välillä säilyvä päiväkohtainen hintahistoria
├── requirements.txt     # Tarvittavat ulkoiset Python-kirjastot
├── esimerkki.png        # Kuvakaappaus valmiista Discord-viestistä
├── README.md            # Projektin dokumentaatio
└── .gitignore           # Estää paikallisen .env-tiedoston päätymisen versionhallintaan
```

## Käyttöönotto paikallisesti

1. **Kloonaa repositorio** ja siirry projektikansioon.
2. **Asenna riippuvuudet:**
   ```bash
   pip install -r requirements.txt
   ```
3. **Lisää Discord-webhookin osoite:** Luo projektin juureen `.env`-tiedosto ja lisää siihen oma webhook-osoitteesi:
   ```env
   DISCORD_WEBHOOK_URL="[https://discord.com/api/webhooks/OMA_WEBHOOK_OSOITE](https://discord.com/api/webhooks/OMA_WEBHOOK_OSOITE)"
   ```
4. **Suorita skripti:**
   ```bash
   python main.py
   ```

## Käyttöönotto GitHub Actionsissa

1. Vie projektin tiedostot GitHub-repositorioon.
2. Avaa repositorion asetukset: **Settings → Secrets and variables → Actions → New repository secret**.
3. Lisää salaisuus nimellä `DISCORD_WEBHOOK_URL` ja liitä arvoksi Discord-webhookin osoite.
4. Ajastus käynnistyy automaattisesti määritellyn aikataulun mukaisesti. Skriptin voi myös käynnistää manuaalisesti **Actions**-välilehdeltä (**Run workflow**).

## Käytetyt teknologiat

* **Python 3.12** (`requests`, `python-dotenv`, `zoneinfo`, `tzdata`, `csv`, `datetime`, `pathlib`, `logging`)
* **