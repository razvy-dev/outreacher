# Audit: erori de date în research și în inputul creativ (N05–N15)

Data: 2026-12-13 · Rulări analizate (artefacte din PostgreSQL, ultima versiune per nod):

- `ea948a8c…` EN → RO (Reel 01)
- `343c6452…` RO → US
- `4e6634cb…` EN → BG

Constrângere: campania sursă nu e publicată, deci **nu există date de performanță**. Toate recomandările
de mai jos folosesc doar fapte first-party, surse publice și verificări deterministe.

Verificare externă: pe 13 dec. am descărcat cu `curl` HTML-ul brut al paginilor `beach-please.ro/line-up` și
`beach-please.ro/?lang=en` și am extras JSON-LD-ul schema.org (fragmentele sunt în anexă). Am încărcat și
`tickets.beach-please.ro` și `bilete.beach-please.ro`.

---

## 1. Pe scurt

1. **Fișa produsului e depășită și pipeline-ul o tratează ca adevăr absolut.** Fișa spune „Line-up-ul se anunță
   în curând". HTML-ul site-ului oficial are un bloc `"year":2027` cu Lil Uzi Vert, Yeat, Swae Lee, Trippie Redd
   și **Ken Carson** (`ken-carson-2027.webp`), plus 3 locuri „Coming soon". Ken Carson apare și în blocul 2025,
   de unde vine probabil confuzia. Deci overlay-ul „Ken Carson" din Reel 01 este susținut de site. Concluzia #14
   din raportul de calitate („artist dintr-o ediție trecută") nu se confirmă. Fact-check-ul
   `fact_unannounced_lineup_name` ar bloca headlinerii reali. Notă: fișa e din seed-ul contului demo, deci
   „line-up neanunțat" poate fi o simplificare intenționată. Problema de fond rămâne: nimic nu compară fișa cu
   sursa first-party.
2. **Web search-ul inventează monede.** Instrucțiunea despre monedă se trimite cu *fiecare* query. Modelul lipește
   apoi afirmații despre monedă în excerpt-uri care n-au legătură, iar rulările se contrazic între ele.
   Obiecția falsă „prețul în EUR creează fricțiune" ajunge până în câmpul `problem` din strategia N12.
3. **Prețurile din research sunt greșite și diferă între rulări.** Run RO: GA Plus = 189. Run US: GA = 179 și
   GA Plus = 189. Site-ul live: **GA = 189 € (era 229 €), GA Plus = 199 €**. Fișa („de la 189 EUR") e corectă,
   dar N12 US a raportat o contradicție bazată pe date false.
4. **Un claim de preț nesusținut trece prin tot pipeline-ul.** Reel-ul RO conține textul „Half the price, the full
   experience.". Pe site, reducerea e de ~17% (189 față de 229), iar countdown-ul arată −30%. N15 păstrează
   textul în varianta US (`already_target_language`). N12, N17 și N18 nu-l semnalează ca problemă: în N18 apare
   doar ca decizie `keep`.
5. **Nodurile creative pornesc cu reguli goale.** `mandatory_disclaimers`, `prohibited_content` și
   `approved_claim_ids` sunt hard-codate `[]` (`creative/copy_service.py:84-88`). Disclaimerul „Line-up subject
   to change" lipsește atât din N14, cât și din copy-ul revizuit N18, în RO și în US.

---

## 2. Erori de date în research

### A. Fapte de produs învechite sau incomplete

| Problemă | Dovadă | Impact |
|---|---|---|
| Line-up-ul e anunțat parțial, dar fișa spune „se anunță în curând" | Site live + excerpt-ul N07 `be18f49d…` („line-up page lists Lil Uzi Vert, Yeat, Swae Lee, Trippie Redd"). N12 RO l-a văzut la `contradictions` și l-a ignorat („acest input aprobat nu validează…") | Strategia interzice cel mai puternic argument de vânzare. Reel 01 e marcat ca risc, deși e corect |
| Prețul e un instantaneu din dec. 2026, iar Short-ul e programat pe **2027-06-01** | `product_context`: „prețul minim afișat … în decembrie 2026". Site: „30% off ends in" (countdown). `price_tier_count: 0` | La publicare, „de la 189 EUR" și „bilete cu reducere" sunt probabil expirate. Nimic nu compară valabilitatea ofertei cu data publicării |
| Tabelul `product_price_tier` e gol | N01 `products[].price_tier_count = 0` | Prețul există doar ca text liber, de unde e extras cu regex (`first_party_offer_claims`) |
| Fișa omite fapte first-party relevante pentru reclame | FAQ-ul JSON-LD de pe site: „Fans under 15 can only enter with a parent or legal guardian"; „up to 8 interest-free monthly installments"; bilete nominale; camping oficial; zboruri OTP/CND | N10 marchează ratele ca `unknown`. Restricția sub 15 ani lipsește din disclaimere. Pentru US/GB/DE lipsește tot contextul de călătorie, deși site-ul îl publică |
| Trei domenii pentru bilete | Copy sursă: `beach-please.ro`. Fișă: `tickets.beach-please.ro`. Web: `bilete.beach-please.ro` | Ambele subdomenii merg, dar nu există un URL canonic. Fact-check-ul dă warning `fact_url_host_mismatch` la fiecare rulare |

### B. Contaminarea cu monedă (`infrastructure/research/openai_web_search.py:120-124`)

Instrucțiunea „verify which currency is legally in force…" e adăugată la toate cele 5 arii. Rezultatul:

- Run RO, `179a5e29…` (consumer_psychology, pagina `beach-please.ro/rules`): „these festival prices are sold in
  **lei (RON), not euro**". Aceeași pagină, citată în offer_fit (`3fc3289c…`), spune „expressed in euro (EUR)".
- Run US, `aed03cf3…`: „sells passes in euros, **the legal currency of Romania on 2026-12-12**". Asta e fals.
- Run US: „USD, effective July 6, 1785" e lipit pe un excerpt Afro Nation. `usa.gov/currency` e clasat la
  **interests**. Două rapoarte BCE sunt clasate la **audience** (RO).
- Efectul în aval: N08, N10 și N12 inventează obiecția „EUR creează fricțiune pentru români". N12 o pune la
  `problem` și la `objections`. Nicio sursă nu susține obiecția.

### C. Excerpt-urile nu sunt citate din pagină

Excerpt-ul e paragraful scris de model, care are atașată o adnotare `url_citation`. Nimic nu verifică dacă
pagina conține cifra sau numele respectiv. Așa apar:

- prețuri greșite (179/189/199 amestecate);
- un line-up căruia îi lipsește Ken Carson;
- un studiu din 2019 (`Romanians-at-festivals-2019.pdf`) etichetat „(2023)";
- o pagină cu titlul „Neversea Festival - 2025" datată „(2026)".

### D. Surse irelevante marcate „available"

O arie devine `available` dacă are măcar o sursă cu `country_code` potrivit (`evidence_services.py`). Calitatea
nu contează. Exemple:

- **competitors** (RO): 1 din 3 surse e chiar `beach-please.ro`, adică brandul propriu.
- **interests** (RO): 5 anunțuri de evenimente de pe zilesinopti.ro, nu date despre interese. Una dintre ele vorbește
  despre monedă.
- **US**: Rolling Loud Orlando, politica de copii la Lollapalooza, plaje din Florida, un eveniment de Crăciun în
  Daytona, Openair Frauenfeld (Elveția) cu `cc=US`. Niciuna nu ajută la vânzarea unui festival din România către
  turiști americani.
- Garda `off_category` e doar lexicală. A eliminat 1–2 citări per rulare și a lăsat restul să treacă.

### E. Metadate greșite

| Câmp | Problemă |
|---|---|
| `published_at` | `null` la **229/229** surse web |
| Prefixul de dată „(YYYY-MM)" | E scris de model și e adesea data evenimentului („(2027-07)" pe homepage). Garda `stale_or_undated` ia anul maxim din text, deci orice pagină care pomenește 2027 trece |
| `language_tag` | E limba căutării, nu a paginii: `beach-please.ro` → `bg`, `bilete.beach-please.ro/?_lang=ro` → `en`. Distribuție: 108 en / 78 bg / 43 ro |
| `country_code` | Setat o singură dată, la prima creare a URL-ului (limitare cunoscută, în jurnal) |
| Codurile de limbă | Sursa e în Glottolog (`stan1293`, `roma1327`), ținta în ISO (`ro`, `en`). Fiecare consumator trebuie să mapeze |

### F. Contextul organizației nu se potrivește cu produsul

- N05 aduce vocea NIBIRU („vorbim cu toată familia, de la copii la bunici", `slang_level: none`) și ICP-uri de
  familie (30–45, 30–50) pentru un festival hip-hop 14+ cu „Ken Carson is going crazy".
- La aria `offer`, N05 aduce produsul greșit („Promenada NIBIRU — bilet Any-Day").
- N12 semnalează corect contradicția, dar nu există un ICP sau o voce la nivel de produs care să o rezolve.
- `source_country = GB` pentru campania în engleză face ca N08 să caute roluri GB, care nu există. Toate cele 20
  de roluri sunt `draft`, deci catalogul de interese e mereu gol.

### G. Defecte în strategia N12

- Hook RO: „**Cinici** zile de hip-hop la mare" (typo într-un câmp care ajunge la copywriter).
- `approved_offer_cta` e propoziția din copy-ul sursă, în limba sursă, plus „→ URL". Run RO primește CTA în
  engleză, iar run US primește CTA în română. N10 propune deja un CTA localizat („Vezi biletele pe …", „See
  tickets at …"), dar N14 nu primește N10.
- `proof: []` deși există trust signals verificabile (date, preț, pagina oficială).
- N08 citează `60d72c80` (homepage, datele festivalului) ca dovadă pentru „cultură street/streetwear". ID-ul de
  dovadă nu susține afirmația.

---

## 3. Ce primește AI-ul când pornește randarea (N14 copy, N15 plan video)

Sursa: `creative/copy_service.py::build_copy_extra_context` și `creative/edit_service.py::build_prompt_context`.

| Primește | Lipsește sau e greșit |
|---|---|
| `approved_strategy` (text liber) | Fapte de ofertă structurate (preț, monedă, URL canonic, date, vârstă, line-up), care acum se extrag din proză |
| `brand_constraints` (proză) | `mandatory_disclaimers = []`, `prohibited_content = []`, `approved_claim_ids = []`. Nicio regulă nu e verificabilă determinist pe structură |
| `approved_offer` = CTA în limba sursă + „→ URL" | CTA-ul localizat din N10 |
| `allowed_evidence_ids` (doar ID-uri) | Conținutul dovezilor. Modelul citează ID-uri pe care nu le vede |
| `source_strategy_analysis` (N04) | N04 dă hook-ul „Ken Carson POV" cu `confidence: high`, în conflict cu strategia. Copywriter-ul primește semnale opuse |
| `on_screen_text_to_replace` | Un marcaj care spune ce text burned-in conține claim-uri (preț „Half the price", nume de artist) și ce acțiune e permisă |
| `approved_strategy` + N04 | Outputul N10 (oferta, CTA localizat, trust signals): N14 nu citește deloc N10 (verificat în `draft_localized_copy_node.py`) |
| — | Data de publicare a Short-ului (2027-06-01), data curentă, valabilitatea ofertei |
| — | Platforma și placement-ul. N11 e mereu `unverified`, deci safe zone e conservatoare și nu există limite de durată |
| — | Vocea la nivel de produs (Beach, Please! ≠ NIBIRU familie) |

Efecte observate în output:

- „Line-up subject to change" lipsește în RO și în US, inclusiv după revizia N18.
- US: hook-ul „The group trip actually happened" e pus peste textul original „Half the price…", care rămâne
  netradus și neverificat în video.
- Copy-ul RO păstrează „Line-up-ul vine curând", deși line-up-ul e anunțat.

---

## 4. Ce putem îmbunătăți (fără date de performanță)

### P0: corectitudinea faptelor

1. **Fișa produsului ca date structurate, datate și versionate.**
   - `lineup: {status: partial, announced: [...], as_of}`
   - `price_tiers` (tabelul `product_price_tier` există deja): nume, preț, monedă, `valid_from`/`valid_to`,
     preț vechi
   - `ticket_url` canonic, `min_age`
   - `mandatory_disclaimers: ["Ages 14+", "Line-up subject to change"]`

   N01 le îngheață, iar N14 le primește ca structură, nu ca proză.
2. **Fapte first-party luate determinist, nu prin LLM.** `beach-please.ro` publică JSON-LD schema.org
   (`MusicEvent.offers` cu preț, monedă, disponibilitate și `validFrom`, plus un `FAQPage`). Line-up-ul pe ani e în
   datele paginii. Un fetch și un parse la N07 dau prețul și line-up-ul exact, fără
   halucinații. Dacă diferă de fișă, apare la gate-ul N13 avertismentul **„fișa produsului pare depășită"**, cu
   ambele valori. Azi fișa câștigă tacit.
3. **Moneda dintr-un tabel, nu din web search.** Un tabel `country → currency, effective_from` (BG → EUR din
   2026-01-01, RO → RON) și o singură sursă oficială per țară. Instrucțiunea de monedă se scoate din prompt-urile
   celorlalte arii.
4. **Verificarea citatului.** Pentru fiecare excerpt cu cifre sau nume proprii, pagina se descarcă și se verifică
   că valorile apar în textul ei. Altfel excerpt-ul se marchează `unverified_paraphrase` și nu poate susține
   claim-uri de preț sau de line-up.
5. **Disclaimere și interdicții structurate în N14 și N17.** `mandatory_disclaimers` și `prohibited_content` se
   umplu din fișă și din N12. Un fact-check determinist verifică prezența fiecărui disclaimer, așa cum fac deja
   verificările de URL și preț.
6. **Claim-urile din textul burned-in.** OCR-ul N03 trece prin aceleași verificări de preț și număr ca și copy-ul.
   „Half the price" trebuie să ajungă la reviewer ca `fact_unsupported_price`, chiar dacă video-ul nu se
   modifică (regula minimal-change).
7. **Valabilitatea în timp.** Se compară `short.date` cu `valid_to` din ofertă și cu `as_of` din fișă. Dacă oferta
   expiră înainte de publicare, rularea se blochează sau cere reconfirmare.

### P1: calitatea research-ului

8. **Reguli mai stricte pentru `available`.** Măcar două surse relevante, de la publisheri diferiți. Domeniul
   brandului se exclude de la `competitors` și se clasifică drept `first_party`.
9. **Metadate reale.**
   - `published_at` din meta-ul paginii (`article:published_time`, JSON-LD `datePublished`);
   - câmpuri separate pentru data evenimentului și data publicării;
   - limba detectată din pagină;
   - `country_code` pe legătura artefact–sursă, nu pe `source_record`.
10. **Query-uri pe tip de piață.** Pentru țări-țintă unde produsul presupune călătorie (US, GB, DE), N06 trebuie să
    planifice „călătorie la festival în Europa", nu „festivaluri hip-hop locale în US".
11. **N09 cu surse publice de reclame.** În UE (RO, BG, DE), Meta Ad Library și TikTok Commercial Content Library
    arată reclamele active, conform DSA. Așa se obțin convenții creative reale ale competitorilor (UNTOLD,
    Neversea, Saga), fără nicio metrică de performanță.
12. **Context de organizație filtrat pe produs.** ICP și voce la nivel de produs, sau N05 filtrat după `product_id`.
    Altfel vocea „familie, fără slang" va contrazice mereu festivalul hip-hop.

### P2: igienă

13. Coduri ISO peste tot (sau o mapare unică la granița N01); revizuirea semnificației `source_country` pentru
    campaniile în engleză.
14. Roluri de interese `reviewed` pentru hip-hop, festivaluri și muzică live în RO, BG, DE, US, GB.
15. CTA localizat produs în N10/N12 și trimis la N14; spell-check pe câmpurile N12.
16. Corectarea raportului de calitate (§2 #14): Ken Carson este pe line-up-ul 2027.

---

## Anexă A: dovezi brute de pe site (curl, 2026-12-13)

`beach-please.ro/line-up`, datele paginii:

```text
..."Trippie Redd","image":"/images/lineup/trippie-redd-2027-v3.webp"},{"name":"Ken Carson",
"image":"/images/lineup/ken-carson-2027.webp"}],"soon":3},{"year":2026,"artists":[{"name":"Playboi Carti",...
```

JSON-LD `MusicEvent.offers` (același pe `/line-up` și pe `/?lang=en`):

```text
General Access 5 Days Pass          189 EUR  InStock  validFrom 2026-07-07
General Access Plus 5 Days Pass     199 EUR  InStock
Golden Circle 5 Days Pass           349 EUR  InStock
VIP 5 Days Pass                     299 EUR  SoldOut
Ultra VIP 5 Days Pass               429 EUR  InStock
Ultra VIP + Golden Circle 5 Days    559 EUR  InStock
```

Nu există `validThrough`. Prețul vechi (229 €) și countdown-ul −30% apar doar în textul paginii.

## Anexă B: cum se reproduce

Artefactele au fost citite din `campaign_workflow_artifact` (ultima versiune per `run_id` și `node_id`) și din
`source_record` (`source_type='web'`). Nu am modificat nimic în baza de date sau în cod.
