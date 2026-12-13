# Brief pentru Gemini: guardrails culturale și de calendar în Outreacher

## Scop

Acest document transferă discuția despre problemele posibile la adaptarea campaniilor între țări și cerințele utilizatorului pentru următoarea etapă.

**Obiectivul pentru Gemini:** să analizeze implementarea ideilor 1 și 2 de mai jos, dar să nu modifice codul înainte să prezinte utilizatorului un plan concret și să primească aprobarea explicită. După aprobare, implementarea trebuie integrată în nodurile LangGraph deja existente. Nu adăugați noduri noi și nu creați un al doilea graph.

## Discuția și deciziile

### Întrebarea inițială

Utilizatorul a propus un caz fictiv în care un interes din țara-sursă este asociat cu un grup demografic, iar în țara-țintă cu un grup complet diferit. A cerut să nu primească răspunsul direct la acel caz, ci să fie analizate alte probleme posibile la adaptarea unei campanii pentru o țară străină și feluri teoretice de a le rezolva.

### Situații suplimentare discutate

Au fost identificate următoarele tipuri de probleme:

1. În țara-sursă, cumpărătorul folosește produsul; în țara-țintă, produsul e cumpărat de altcineva ca dar.
2. Același hobby are rol competitiv într-o țară și rol social în alta.
3. Tonul glumeț este prietenos într-o piață, dar poate părea lipsit de seriozitate sau de respect în alta.
4. O sărbătoare este un moment comercial într-o țară, dar are puțină relevanță ori o semnificație solemnă în alta.
5. Clienții au încredere în creatori online într-o țară, dar în profesioniști locali ori familie în alta.
6. Prețul accesibil într-o piață poate depăși bugetul publicului vizat în alta.
7. Oamenii pot prefera abonamente într-o piață și achiziții unice în alta.
8. Grupul vizat poate folosi platforme sociale diferite în țara-țintă.
9. Un gest vizual obișnuit într-o țară poate avea o semnificație insultătoare sau politică în alta.
10. Un creator cunoscut în țara-sursă poate fi necunoscut sau asociat unui concurent în piața-țintă.
11. O campanie bazată pe vreme caldă și activități în aer liber se poate transfera prost într-o piață cu alt sezon și alte rutine.
12. O afirmație despre produs poate necesita alt tip de dovadă sau altă formulare în piața-țintă.
13. Publicul potențial poate fi concentrat în orașe mari într-o țară și în orașe mici în alta, cu obiceiuri media diferite.
14. Un interes poate fi larg răspândit într-o piață și asociat cu o anumită regiune sau comunitate în alta.
15. O campanie poate funcționa într-o piață datorită notorietății brandului, notorietate care lipsește în țara-țintă.

### Ideile utilizatorului pentru funcționalități

Utilizatorul a propus:

- Un flag care recunoaște comportamente, semne, cuvinte și expresii ce pot fi ofensatoare într-o anumită regiune și se asigură că nu sunt folosite în campanie.
- Folosirea calendarului local pentru a identifica sărbători sau perioade în care organizarea unui eveniment poate fi nepotrivită ori publicul vizat ar putea să nu participe.
- Folosirea vacanțelor și a perioadelor de concediu pentru a identifica momente când familiile pot participa cu copiii sau când anumite categorii de public au timp să participe.
- În conversație s-a menționat și fezabilitatea meteo pentru evenimente, de exemplu un concert în aer liber în frig extrem.

Răspunsul anterior a separat ideile în trei domenii:

1. **Risc cultural:** limbaj, simboluri, gesturi, comportamente, imagini sau referințe sensibile.
2. **Potrivire cu calendarul:** sărbători, comemorări, vacanțe școlare și perioade de disponibilitate a publicului.
3. **Fezabilitate practică:** anotimp și condiții meteo în funcție de locație și tipul de eveniment.

**Cerința curentă este să fie implementate ideile 1 și 2. Ideea 3 (fezabilitatea meteo) este în afara scopului acestei implementări și trebuie propusă ca follow-up separat, nu strecurată în implementarea curentă.**

Feedbackul anterior a recomandat să existe nivele de severitate, explicații, surse și nivel de încredere; modelul să propună riscuri, nu să decidă singur adevărul cultural; cazurile neclare să ajungă la verificare umană; iar sărbătorile, vacanțele și disponibilitatea publicului să fie tipuri distincte de semnal.

## Constatări despre repository

Repository-ul este la `/Users/alexpatrasescu/Personal_Projects/outreacher`.

1. Specificația produsului cere identificarea riscurilor culturale și a ambiguităților de traducere ca M3.6 [product-spec.md](docs/spec/product-spec.md), dar cerința este marcată P1. Cerințele M2/M3 descriu și segmente motivaționale, dovezi, incertitudini și rezultate explicite de tip unknown.
2. Graph-ul apelat de task-ul de internaționalizare conține în prezent doar `localize_campaign` și `localize_shorts` ([graph.py](backend/app/infrastructure/workflows/campaign_generation/graph.py)). Task-ul generează apoi voiceover-ul și render-ul.
3. Generarea activă primește țara, textul sursă, obiectivul, descrierea/numele produsului și Shorts. Promptul cere căutare în cunoștințele organizației pentru guidance despre brand, produs și audiență. Output-ul `LocalizedCampaignDraft`/`LocalizedShortDraft` conține copy și rationale, fără câmpuri structurate pentru riscuri culturale, sărbători, surse, încredere ori verdict de review ([generation_schemas.py](backend/app/modules/campaign_internationalization/generation_schemas.py), [campaign_internationalization.py](backend/app/infrastructure/tasks/campaign_internationalization.py)).
4. Există contracte de research și audience mapping în `nodes/research_contracts.py`, dar nu sunt conectate la graph-ul activ. Înainte de orice editare, Gemini trebuie să verifice starea efectivă a branch-ului și toate nodurile disponibile.
5. Există un endpoint separat pentru matching de interese, bazat pe similitudinea rolurilor și marcat `qualitative`; el nu reprezintă un checker cultural și nu este apelat de graph-ul activ ([service.py](backend/app/modules/interests/service.py)).
6. Seed-ul de roluri culturale este mic și documentat ca draft; journal-ul indică 8 entități, 20 de roluri și 4 țări-pilot, cu rolurile inițial în starea `draft` ([journal](journal/razvan/2026-12-12-interest-taxonomy-models.md)). Repository-ul matcherului nu filtrează rolurile după status. Nu folosiți acele roluri ca sursă de adevăr fără să verificați starea curentă și aprobarea.
7. Rezultatele internaționalizării afișează copy, rationale și Shorts, fără o secțiune de dovezi/riscuri locale ([campaign-internationalization-results.tsx](frontend/src/components/campaigns/campaign-internationalization-results.tsx)).
8. Job-ul internaționalizării citește input-ul și Shorts curente ale campaniei-sursă când începe job-ul; journal-ul notează că nu se face snapshot al listei de Shorts la submit. E important ca planul să precizeze cum se leagă noile evaluări de input-urile exacte.
9. Produsul curent este orientat în principal spre adaptarea reclamelor și conține un calendar de planificare a conținutului. Nu presupuneți că există deja un model complet de eveniment fizic cu locație, capacitate, public copii/adulți, dată și flexibilitate. Planul trebuie să precizeze care parte din ideea de calendar poate fi aplicată cu datele existente și ce informații lipsesc pentru evenimente reale.

Fișierele și cerințele repository-ului care trebuie citite înainte de implementare:

- `AGENTS.md` și `backend/AGENTS.md`;
- `docs/spec/product-spec.md` și `docs/spec/technical-spec.md`;
- `docs/spec/<contributor>-tasks.md` pentru contributorul autorizat;
- `docs/plans/razvan/campaign-video-quality-node-roadmap.md`;
- codul graph-ului și al nodurilor existente, task-ul de internaționalizare și modulele research/country/language/campaign;
- jurnalele recente din `journal/`, mai ales cele ale celorlalți contributori.

## Scope-ul propus pentru implementare după aprobare

### Ideea 1 — Guardrail de risc cultural

Detectează candidați de risc în copy și, dacă infrastructura nodurilor existente permite, în transcrieri/OCR și elemente vizuale deja extrase. Domeniile posibile includ:

- cuvinte, expresii, slang, traduceri literale și ambiguități de limbă;
- gesturi, simboluri, comportamente și referințe culturale vizibile ori descrise în material;
- aplicabilitatea regională/comunitară, nu doar țara;
- explicația riscului și ce recomandă sistemul: evită, reformulează, cere review sau nu a găsit risc cunoscut.

Un rezultat ar trebui să poată reprezenta severitatea, tipul riscului, textul/segmentul vizual vizat, locale/regiunea, sursele, timestamp-ul/valabilitatea, încrederea, explicația și recomandarea. Folosiți un rezultat structurat, nu doar text liber în rationale.

Riscul trebuie să influențeze generarea: materialele marcate ca risc confirmat nu se reutilizează automat în copy/creative. Semnalele incerte nu trebuie transformate în reguli universale; marchează review-ul. Păstrați contextul: citat istoric, negație, discuție critică sau folosire educațională pot schimba sensul. Evitați false positives printr-un verdict de review și posibilitate de override auditat.

### Ideea 2 — Calendar cultural și disponibilitatea publicului

Pentru țara/regiunea și locale țintă, identificați:

- sărbători religioase/culturale și zile de comemorare relevante pentru planificare;
- perioade în care un eveniment comercial/entertainment ar fi nepotrivit sau ar necesita atenționare;
- vacanțe școlare și perioade de concedii relevante pentru participarea familiilor ori altor segmente, cu scope-ul populației și sursa vizibile;
- posibile ferestre favorabile/nefavorabile doar ca ipoteze documentate, nu certitudini despre comportamentul tuturor locuitorilor.

Rezultatul trebuie să distingă cel puțin: conflict sensibil, public probabil indisponibil, perioadă potențial favorabilă și unknown. Să permită date alternative și review/override uman. Vacanța școlară nu înseamnă automat că familiile sunt libere, iar sărbătoarea nu înseamnă că nimeni nu participă. Fiecare concluzie trebuie să indice regiunea, audiența relevantă, intervalul, sursa și încrederea.

**În afara scope-ului curent:** prognoza meteo, praguri de temperatură/ploaie, compararea datelor istorice meteo și decizia de fezabilitate fizică a unui eveniment. Păstrați aceste extensii ca un punct viitor separat.

## Constrângere arhitecturală obligatorie

Utilizatorul a cerut explicit ca implementarea să fie făcută **în nodurile LangGraph deja existente**, pentru a evita clutter-ul.

- Nu adăugați noduri noi, un graph nou sau module de noduri paralele.
- Înainte de cod, identificați nodurile deja conectate în fluxul real și propuneți ce noduri existente vor conține fiecare responsabilitate. Verificați graph-ul activ, nu presupuneți că toate fișierele `nodes/` sunt conectate.
- Dacă un nod existent are responsabilități prea diferite, explicați concret compromisul și propuneți integrarea minimă în nodul existent înainte să editați.
- Pot fi necesare contracte tipizate, prompt-uri versionate, persistență, servicii/adaptoare de research sau UI; propuneți-le separat de noduri și justificați fiecare fișier nou pentru a evita clutter-ul. Respectați convenția repository-ului: business logic/research/DB/provider details aparțin serviciilor, iar nodurile rămân orchestrare subțire.
- Nu modificați `graph.py` decât dacă există o instrucțiune explicită separată de la owner/Razvan și autorizație compatibilă cu `AGENTS.md`. Dacă pentru conectarea unei funcționalități sunt necesare edge-uri noi, spuneți asta în plan și cereți decizia înainte de implementare.
- Verificați regulile de ownership din `AGENTS.md`; nu implementați task-ul unui alt contributor. Cereți identitatea de contributor dacă lipsește și este necesară conform regulilor repository-ului.

## Prompt final pentru Gemini

```text
Lucrează în repository-ul Outreacher: /Users/alexpatrasescu/Personal_Projects/outreacher. Citește integral acest brief și inspectează repository-ul relevant.

Vreau să implementez numai:
1. detectarea și evitarea/review-ul pentru comportamente, semne, cuvinte, expresii și referințe care pot fi ofensatoare sau sensibile în regiunea/locale-ul țintă;
2. verificările de calendar local: sărbători și comemorări care pot face un eveniment nepotrivit, plus vacanțe/perioade relevante pentru disponibilitatea probabilă a publicului.

Fezabilitatea meteo și predicțiile de vreme sunt explicit în afara scope-ului acestei implementări.

Constrângere obligatorie: implementează în nodurile LangGraph deja existente. Nu crea noduri noi, graph-uri noi sau module duplicate. Inspectează care noduri sunt conectate în fluxul activ și propune folosirea lor. Nu presupune că orice fișier din `nodes/` este utilizat. Nodurile trebuie să rămână subțiri; pune business logic, accesul la surse, scoring și persistența în servicii/adaptoare cu contracte tipizate, dacă este nevoie. Orice fișier nou trebuie justificat ca necesar și minim.

IMPORTANT — workflow în două faze:
FAZA 1 (acum): citește `AGENTS.md`, `backend/AGENTS.md`, specificațiile relevante, contributor task file-ul autorizat, roadmap-ul și jurnalele recente; inspectează graph-ul, nodurile existente, input-urile și schemele. Apoi prezintă-mi un plan de implementare revizuibil și concret. Nu modifica niciun fișier și nu începe implementarea în această fază. Oprește-te după plan și așteaptă aprobarea mea explicită.

Planul trebuie să includă:
- ce noduri existente, exact după nume și fișier, vei modifica și ce responsabilitate va primi fiecare;
- dacă nodurile sunt conectate în graph-ul folosit efectiv de Taskiq și orice gap de integrare;
- input-urile necesare pentru locale/regiune, tipul evenimentului, perioada, audiență inclusiv copii/familii, și care lipsesc din modelul curent;
- schema rezultatelor pentru riscuri culturale și calendar: severitate/categorie/status, explicație, locale și perioadă, audiență relevantă, evidence IDs/URL/date, încredere, recomandare, unknowns și override/review;
- sursele de date propuse și cum vei distinge date verificate de ipoteze, surse învechite și conflicte;
- cum previi folosirea unui semnal cultural cu încredere mică drept interdicție universală și cum tratezi citate, negații sau context critic;
- cum vor opri ori redirecționa riscurile confirmate generarea copy/creative fără a bloca inutil cazurile incerte;
- cum vor apărea rezultatele și aprobările în UI/API;
- fișierele existente și noi anticipate, inclusiv migrații/prompt-uri, și motivul fiecăruia;
- cum respecți ownership-ul contributorilor și orice decizie arhitecturală care trebuie ridicată lui Razvan înainte de cod;
- ordinea implementării, verificările manuale și limitările cunoscute.

Nu marca o zi de sărbătoare sau vacanță ca universală pentru o țară dacă sursa nu justifică acel scope. Nu inventa surse, date, reguli culturale sau preferințe de participare. Dacă nu există date suficiente, întoarce `unknown`/`needs_review`. Separă un conflict cultural sensibil de o ipoteză că publicul poate fi mai puțin disponibil. Nu include vremea în implementarea curentă.

După ce aprob planul într-un mesaj ulterior, implementează exact scope-ul aprobat respectând `AGENTS.md`. Păstrează toate schimbările existente. Nu modifica `graph.py` fără autorizarea cerută de regulile repository-ului; dacă integrarea cere wiring în graph, descrie blocajul și cere decizia înainte să editezi acel fișier. După implementare, raportează fișierele, verificările efectuate, limitările și handoff-urile. Nu adăuga teste automate dacă regulile repository-ului le interzic.
```
