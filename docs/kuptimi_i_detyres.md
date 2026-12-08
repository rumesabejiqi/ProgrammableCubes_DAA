# Kuptimi i detyrës: Programmable Cubes – optimizimi inteligjent i montimit të anijeve kozmike modulare

Lënda: Dizajni dhe Analiza e Algoritmeve. Projekti bazohet në sfidën zyrtare të ESA-s
**SpOC 3: Programmable Cubes** (GECCO 2024). Të gjitha rezultatet janë llogaritur me simulatorin dhe
vlerësuesin **zyrtar të ESA-s, të pandryshuar**.

Ky dokument shpjegon, hap pas hapi, çka është problemi, si funksionojnë algoritmet tona, çka ndryshon te
ISS, JWST dhe Enterprise, çfarë rezultatesh morëm, dhe si t'u përgjigjemi pyetjeve të mundshme.

---

## 1. Problemi me fjalë të thjeshta

Kemi shumë kube të vegjël (robotë) që janë të ngjitur bashkë në një strukturë. Secili kub ka një **tip**
(p.sh. ngjyrë/funksion). Ne duhet t'i lëvizim kubet që struktura të marrë formën e një anijeje kozmike:

| | ISS | JWST | Enterprise |
|---|---:|---:|---:|
| Numri i kubeve N | 148 | 643 | 1,472 |
| Numri i tipeve | 3 | 6 | 10 |
| Komanda maksimale L_max | 6,000 | 30,000 | 100,000 |
| Kube të sakta në fillim | 22 | 143 | 336 |

**Si lëviz një kub?** Një kub nuk mund të fluturojë. Ai vetëm **rrotullohet rreth një skaji** të një kubi
fqinj (si një zar që e kthen anash). Ka 6 komanda: rrotullim rreth boshtit x, y ose z, në drejtim të
akrepave ose kundër tyre.

**Dy rregulla të forta:**

1. **Lidhshmëria:** gjatë gjithë kohës struktura duhet të mbetet një copë e vetme. Një kub mund të lëvizë
   vetëm nëse, kur e heqim, pjesa tjetër mbetet e lidhur.
2. **Hapësira:** ESA ka **48 modele lëvizjeje**. Secili model thotë cilat qeliza rreth kubit duhet të jenë
   bosh dhe cilat të zëna, që rrotullimi të jetë i mundur.

Nëse një komandë nuk lejohet, ESA e injoron, **por prapë e numëron**.

### 1.1 Si vlerësohet zgjidhja

Zgjidhja është një listë komandash. ESA e vlerëson kështu:

  F = 0.9 · C/N + 0.1 · (1 − L/L_max),  f = −(F − F₀)/(1 − F₀)

* **C** = sa kube qëndrojnë në një qelizë të objektivit me tipin e duhur,
* **L** = sa komanda kemi përdorur.

**f më e ulët është më mirë** (−1 do të ishte e përsosur). Pra duam **shumë kube të sakta** dhe **pak komanda**.

**Zbulimi ynë kryesor (Teorema T1):** kjo formulë është e njëjtë me maksimizimin e

  **Φ = w · C − L**, ku w = 9 · L_max / N.

Pra **një kub i saktë vlen sa w komanda**: 365 te ISS, 420 te JWST, 611 te Enterprise. Kjo na tregon
gjithmonë nëse një lëvizje ia vlen: nëse për të vendosur një kub shpenzojmë më pak se w komanda, rezultati
përmirësohet (Teorema T2).

### 1.2 Pse është i vështirë?

* Hapësira e zgjidhjeve është gjigante: rreth **10^17,690** zgjidhje të mundshme për ISS dhe **10^394,606**
  për Enterprise. Kërkimi i plotë është i pamundur edhe për problemin më të vogël.
* Lëvizja e një kubi varet nga të gjithë kubet përreth, dhe struktura s'guxon të ndahet.

Prandaj përdorim **algoritme të sakta vetëm aty ku problemi është i vogël** (rruga e një kubi të vetëm) dhe
**heuristika** për problemin e plotë. Nuk pretendojmë se problemi është NP i vështirë, sepse nuk kemi provë
për këtë version të saktë.

---

## 2. Fazat e projektit (çka bëmë, me radhë)

| Faza | Çka bëmë |
|---|---|
| 0–1 | Ngritja e projektit, instalimi i kodit zyrtar të ESA-s |
| 2 | Analiza e problemit: kufiri i poshtëm (sa komanda duhen të paktën) me algoritmin Hungarez |
| 3 | Modeli formal: përkufizimet, teoremat T1–T3, vetitë e lëvizjeve (p.sh. çdo lëvizje mund të kthehet mbrapsht) |
| 4 | Algoritmet bazë: ecje e rastësishme dhe algoritëm lakmitar (greedy) |
| 5 | Dizajni i algoritmit tonë **MAPLE** dhe provat e tij |
| 6 | Implementimi i MAPLE |
| 7 | Optimizimi: cache, rregulli kundër mbylljes (SEAL), lëvizje të reja |
| 8 | Eksperimentet: krahasimi statistikor me algoritmet bazë |
| 9 | Vizualizimi: figura, animacione, shikues 3D |
| 10 | Analiza e algoritmeve: kompleksiteti, korrektësia, teknikat e përdorura |
| 11 | Përmirësimi i parë: **mbushja nga brenda jashtë** |
| 12 | Përmirësimi i dytë: **rregulli i çiftit të hyrjes** dhe **transaksionet e fundit (endgame)** |

---

## 3. Algoritmet bazë (Faza 4)

1. **Ecja e rastësishme:** zgjedh komanda të ligjshme rastësisht. Shërben si "pika zero".
2. **Greedy (lakmitar):** në çdo hap zgjedh komandën që e përmirëson më së shumti rezultatin në atë moment.
   Problemi: shumicën e kohës asnjë komandë e vetme nuk e përmirëson rezultatin, sepse një kub duhet të bëjë
   disa hapa para se të arrijë në vendin e duhur. Prandaj greedy ngec herët.

---

## 4. Algoritmi ynë: MAPLE (Fazat 5–8)

**MAPLE** = *Macro-move Assembly with Path planning, Lookahead and Eviction*.

Ideja kryesore: **në vend që të zgjedhim komanda të veçanta, planifikojmë udhëtimin e plotë të një kubi.**

### 4.1 Pesë hapat e MAPLE

1. **Cilët kube mund të lëvizin?** Një kub mund të shkëputet vetëm nëse nuk është **pikë artikulimi** në
   grafin e kontakteve (pa të struktura do të ndahej). Me **algoritmin e Tarjanit (DFS)** i gjejmë të gjitha
   pikat e artikulimit në kohë O(N), në vend të O(N³). *(Lema L1, e provuar)*
2. **Ku mund të shkojë një kub?** Kur lëviz vetëm një kub, lëvizjet e tij formojnë një graf mbi qelizat.
   Me **BFS** gjejmë rrugën më të shkurtër të saktë drejt një qelize të lirë të objektivit me tipin e tij.
   *(Lema L2, e provuar)*
3. **A ia vlen?** Sipas T2, e vendosim kubin vetëm nëse rruga ka më pak se w komanda.
4. **Renditja e lëvizjeve (VND):** provojmë lëvizjet nga më e thjeshta te më e ndërlikuara:
   * **PLACE:** vendos një kub në vendin e duhur;
   * **RELAY:** zhvendos një kub të saktë në një vend tjetër të saktë, nëse kjo hap rrugë për një tjetër;
   * **EVICT:** largon një kub të tipit të gabuar nga një qelizë e objektivit;
   * **LOOKAHEAD / PEEL:** zhvendosje të vogla që hapin rrugë për hapat e ardhshëm.
5. **GRASP:** zgjedhim rastësisht ndër 3 lëvizjet më të mira dhe e përsërisim algoritmin me seed-e të
   ndryshme; mbajmë rezultatin më të mirë.

**Rregulli SEAL (Faza 7):** nuk e mbushim një qelizë nëse kjo do ta mbyllte plotësisht një qelizë bosh fqinje
(të gjashtë faqet e zëna), sepse ajo qelizë nuk do të mund të mbushej më.

**Shpejtësia (Faza 7):** cache me invalidim lokal (vetëm në distancë 2 nga kubi që lëvizi) e bëjnë algoritmin
~12 herë më të shpejtë **me rezultat identik** (e provuar dhe e testuar).

### 4.2 Pse MAPLE është i saktë

* Çdo komandë që MAPLE e jep është e ligjshme në simulatorin e ESA-s (L2).
* Numri i kubeve të sakta **nuk zvogëlohet kurrë**.
* Algoritmi **përfundon** (çdo hap ose shton një kub të saktë ose kufizohet nga numri i provave).
* Në fund, çdo zgjidhje kontrollohet nga **vlerësuesi zyrtar i ESA-s**. Nëse rezultati ynë ndryshon nga ai i
  ESA-s, programi ndalet me gabim.

**Kompleksiteti:** në rastin më të keq O(N⁴); në praktikë matëm rreth N^1.96.

### 4.3 Rezultatet e Fazës 8

| Fitness mesatar (më e ulët = më mirë) | Ecje e rastësishme | Greedy | **MAPLE** |
|---|---:|---:|---:|
| ISS (30 seed-e) | −0.013 | −0.307 | **−0.938** |
| JWST (10 seed-e) | −0.006 | −0.238 | **−0.769** |
| Enterprise (3 seed-e) | −0.004 | −0.133 | **−0.870** |

MAPLE fiton në çdo seed të çdo problemi (A12 = 1.00).

---

## 5. Faza 11: mbushja nga brenda jashtë

**Problemi që pamë:** qelizat që mbeteshin bosh ishin kryesisht **në brendësi** të formës. Kur mbushet fillimisht
sipërfaqja, brendësia mbyllet dhe nuk arrihet më.

**Zgjidhja:** çdo qelize i llogaritim **thellësinë** (sa larg është nga sipërfaqja, me BFS). Kur një kub zgjedh
ku të shkojë, ndër qelizat që i arrin (deri në 3 komanda më larg se më e afërta) **zgjedh më të thellën**.

**Rezultati:** JWST nga −0.772 në **−0.885** (+57 kube për ekzekutim), ISS nga −0.938 në −0.957, Enterprise nga
−0.877 në −0.903. Zgjidhja më e mirë e JWST: **597 / 643** kube.

---

## 6. Faza 12: rregulli i çiftit të hyrjes dhe transaksionet e fundit

### 6.1 Çka zbuluam

Analizuam zgjidhjet më të mira të Fazës 11 dhe pyetëm: *pse kubet e fundit nuk vendosen dot?*
Rezultati: te JWST **32 nga 39** qelizat bosh, te Enterprise **72 nga 84**, ishin të **vdekura**: nuk mund të
mbusheshin më pa lëvizur kube që tashmë ishin në vendin e duhur.

### 6.2 Lema e çiftit të hyrjes (e provuar)

> Një kub mund të hyjë në një qelizë bosh *h* vetëm nëse ekzistojnë dy drejtime **pingule** *a* dhe *b*
> të tilla që qelizat *h+a*, *h+b* dhe *h+a+b* (këndi mes tyre) janë bosh ose aty është vetë kubi që lëviz.

**Prova:** e kontrolluam me kompjuter **secilin nga 48 modelet e lëvizjes së ESA-s** (provë me shterim), dhe
e testuam edhe në 3,000 situata të rastësishme. Arsyeja: kur kubi rrotullohet rreth një skaji, ai "fshin"
hapësirën anash, prandaj i duhen dy anë të lira pingule dhe këndi mes tyre.

**Pse është e rëndësishme:** rregulli i vjetër SEAL e kapte vetëm rastin kur të 6 faqet janë të zëna. Lema e re
e kap rastin e vërtetë: mjafton që asnjë nga 12 "çiftet e hyrjes" të mos jetë i lirë.

### 6.3 Ndërtimi në dy faza

* **Faza 1:** MAPLE me rregullin e ri: nuk e mbush një qelizë nëse kjo e lë një fqinj bosh **pa çift hyrjeje**.
* **Faza 2:** rregulli i ri e bllokon veten në fund (çdo qelizë e mbetur do të bllokonte një fqinj), prandaj
  e çaktivizojmë dhe MAPLE vazhdon me rregullin e vjetër.

### 6.4 Transaksionet e fundit (endgame)

Pasi ndërtimi ndalet, provojmë lëvizje që përfshijnë **disa kube njëkohësisht**:

| Transaksioni | Çka bën |
|---|---|
| **PLACE** | vendos kubin që ka rrugën më të shkurtër drejt një vendi të lirë të tipit të tij |
| **EXCAVATE** (gërmim) | ngre 1–3 kube rreth një vrime, fut një kub të tipit të duhur, i kthen kubet e ngritur |
| **MIGRATE** (zhvendosja e vrimës) | një kub i saktë i të njëjtit tip rrëshqet në vrimë, kështu vrima lëviz një qelizë drejt sipërfaqes; përsëritet derisa një kub i lirë ta mbushë |
| **EVICT / DIG** | një kub i gabuar mbi objektiv del jashtë (nëse është i "varrosur", ngremë fqinjët), dhe vendi i tij mbushet |
| **UNPEEL** | një degë kubesh të gabuar çmontohet nga maja, pastaj vendoset kubi që e mbante |

**Rregulli i pranimit:** një transaksion **mbahet vetëm nëse shton të paktën një kub të saktë dhe kushton më pak
se w komanda për çdo kub të fituar**. Përndryshe **zhbëhet saktësisht**, komandë pas komande (çdo lëvizje ka
lëvizjen e kundërt).

**Teorema (Faza 12):** endgame nuk e përkeqëson kurrë rezultatin dhe përfundon.
*Prova:* çdo transaksion i pranuar e rrit Φ = w·C − L; një i refuzuar e lë të njëjtë. Çdo transaksion i
pranuar shton ≥ 1 kub të saktë, dhe C ≤ N, pra ka më së shumti N − C transaksione të pranuara. ∎

**Kontrolli:** me rregullin e ri të fikur, ndërtimi i Fazës 12 është **bajt për bajt i njëjtë** me Fazën 11
(testuar, dhe 30 / 30 ekzekutime ISS identike). Faza 8 dhe Faza 11 nuk u ndryshuan fare.

---

## 7. Çka ndodh konkretisht te secili problem

### ISS (148 kube, 3 tipe)

* Problemi më i vogël. MAPLE e Fazës 8 i vendos **të 148 kubet** me 526 komanda: **f = −0.9886**.
* Faza 12 (30 seed-e): mesatarja nga **−0.957** (Faza 11) në **−0.981**, +3.2 kube për ekzekutim,
  më mirë në 25 nga 30 seed-e (p ≈ 10⁻⁶). Shumica e ekzekutimeve tani i vendosin të 148 kubet.
* Rasti tipik që e zgjidhi Faza 12: dy kube të gabuar ishin "të varrosur" njëri mbi vendin e tjetrit;
  transaksioni **DIG** i nxjerr dhe i ndërron.

### JWST (643 kube, 6 tipe)

* Forma ka shumë pjesë të brendshme dhe "xhepa", prandaj mbushja është e vështirë.
* Faza 8: 543 kube (−0.789) → Faza 11: 597 kube (−0.895) → **Faza 12: 624 kube me 3,119 komanda,
  f = −0.94714** (seed 6).
* Në 12 seed-et që nuk u përdorën për rregullim (8–19): mesatarja nga **−0.876** (Faza 11) në **−0.929**,
  +27.5 kube për ekzekutim, më mirë në 12 nga 12 (p < 0.001). Vetëm rregulli i ri, mbi endgame-in, shton
  +6.2 kube (p = 0.008).
* Lëvizja që ndihmoi më së shumti këtu: **MIGRATE**. Vrimat e tipit 1 janë brenda zonave të mëdha të tipit 1,
  prandaj vrima mund të "ecë" drejt sipërfaqes.

### Enterprise (1,472 kube, 10 tipe)

* Problemi më i madh dhe më i ngadalshëm (një ekzekutim zgjat 20–45 minuta).
* Faza 8: 1,350 kube (−0.885) → Faza 11: 1,375 kube (−0.906) → **Faza 12: 1,458 kube me 6,967 komanda,
  f = −0.97765** (seed 1).
* 7 ekzekutime: mesatarja **−0.972** (1,451 kube). Krahasuar me Fazën 11 në të njëjtat 3 seed-e: +83 kube,
  3 nga 3 më mirë (tre ekzekutime janë shumë pak për test statistikor, p = 0.10).
* Këtu buxheti i komandave është i madh (një kub vlen 611 komanda), prandaj endgame mund të bëjë
  gërmime të shtrenjta dhe prapë të fitojë.

---

## 8. Si e dimë që rezultatet janë të sakta

1. **Vlerësuesi zyrtar i ESA-s, i pandryshuar**, llogarit çdo rezultat.
2. **Kontroll i dyfishtë:** rezultati që parashikojmë ne duhet të jetë i barabartë me atë të ESA-s, përndryshe
   programi ndalet.
3. **Zgjidhjet më të mira rikontrollohen** në një proces të ri vetëm me kodin e ESA-s, në formatin zyrtar
   të dorëzimit.
4. **Teste automatike** (pytest) krahasojnë kodin tonë me funksionet e ESA-s: lëvizjet e ligjshme,
   lidhshmërinë, rezultatin.
5. **Statistika:** seed-e fikse, intervale besueshmërie (bootstrap), testi Mann–Whitney U, A12, testi
   Wilcoxon për çifte, korrigjimi Holm për shumë teste. Parametrat zgjidhen në disa seed-e dhe matën në
   seed-e të tjera (held-out), që të mos mashtrojmë veten.
6. **Të gjitha versionet ruhen:** Faza 8, 11 dhe 12 kanë secila ekzekutimet, zgjidhjet dhe figurat e veta.

---

## 9. Teknikat e lëndës që i përdorëm

| Teknika | Ku |
|---|---|
| Modelimi dhe reduktimi i problemit | lëvizjet → graf gjendjesh; f → Φ = w·C − L |
| Kufij të poshtëm | algoritmi Hungarez (caktimi optimal kub → qelizë) |
| BFS | rruga më e shkurtër e një kubi; thellësia e qelizave |
| DFS | algoritmi i Tarjanit për pikat e artikulimit |
| Algoritme lakmitare | greedy; vendosja "më e lira së pari" |
| Kërkim lokal, VND | PLACE → RELAY → EVICT → LOOKAHEAD → PEEL |
| Algoritme të rastësishme | GRASP, rifillime me seed-e |
| Memoizim / cache | cache me invalidim lokal të provuar |
| Prova me shterim | lema e çiftit të hyrjes mbi 48 modelet |
| Funksion potencial | Φ rritet me çdo transaksion → endgame përfundon |
| Paralelizëm | seed-et ekzekutohen paralelisht |
| Analizë asimptotike dhe empirike | O(N⁴) teorik, ~N^1.96 i matur |
| Statistikë | Mann–Whitney, A12, Wilcoxon, Holm, bootstrap |

---

## 10. Pyetje që mund t'i bëjë profesori (me përgjigje)

**Pse nuk përdorët kërkim të plotë (brute force)?**
Sepse ka rreth 10^17,690 zgjidhje vetëm për ISS. Edhe BFS deri te zgjidhja më e shkurtër do të vizitonte
rreth 10^559 nyje. Përdorëm kërkim të saktë vetëm për rrugën e një kubi, ku problemi është i vogël.

**Pse BFS dhe jo Dijkstra?**
Çdo komandë kushton njësoj (1), pra grafi është pa pesha. BFS jep rrugën më të shkurtër në O(V + E).

**Pse Tarjan?**
Për të ditur cilët kube mund të lëvizin pa e ndarë strukturën. Kontrolli naiv (heq çdo kub dhe bën BFS) kushton
O(N²) për kub, pra O(N³) për të gjithë. Tarjan i gjen të gjitha pikat e artikulimit me një DFS në O(N).

**Çka është w dhe pse është i rëndësishëm?**
Është "çmimi" i një kubi në komanda. Nga formula e ESA-s vërtetuam se minimizimi i f është i njëjtë me
maksimizimin e Φ = w·C − L. Prandaj një lëvizje ia vlen vetëm nëse kushton më pak se w komanda për kub.

**Si e dini që endgame nuk e prish rezultatin?**
Çdo transaksion mbahet vetëm nëse Φ rritet; përndryshe zhbëhet saktësisht me komandat e kundërta. Pra rezultati
vetëm përmirësohet, dhe meqë çdo transaksion i pranuar shton një kub, numri i tyre është i kufizuar.

**Çka është e re në Fazën 12?**
Lema e çiftit të hyrjes (e provuar mbi të 48 modelet e ESA-s), ndërtimi në dy faza, dhe transaksionet
EXCAVATE, MIGRATE, DIG, UNPEEL me rregullin e pranimit që garanton përmirësim.

**A është zgjidhja optimale?**
Jo, dhe nuk e pretendojmë. Kemi kufirin e poshtëm (−0.9948 / −0.9949 / −0.9968 për një montim të përsosur),
dhe matim sa larg jemi prej tij.

**Pse mbeten ende disa kube jashtë te JWST (19) dhe Enterprise (14)?**
Algoritmi ynë lëviz një kub (ose pak kube) në një kohë;
vrimat e fundit janë në "xhepa" ku nuk hyn dot asnjë kub pa e çmontuar një pjesë të madhe. Për këtë do të
duhej një planifikim global i shumë kubeve njëkohësisht, që është hapi i ardhshëm.

**A mund ta riprodhoj rezultatin?**
Po. Çdo eksperiment ka seed fiks dhe komandën e vet në README; ekzekutimet janë deterministe.

---

## 11. Përmbledhje në një paragraf

Ndërtuam **MAPLE**, një algoritëm që planifikon udhëtimin e plotë të çdo kubi me BFS, përdor Tarjanin për
të ruajtur lidhshmërinë, dhe e zgjedh çdo lëvizje sipas një formule të provuar (Φ = w·C − L). Pastaj e
përmirësuam dy herë: në Fazën 11 duke mbushur nga brenda jashtë, dhe në Fazën 12 duke zbuluar dhe provuar
**lemën e çiftit të hyrjes** dhe duke shtuar **transaksione me shumë kube** që pranohen vetëm kur e përmirësojnë
rezultatin. Zgjidhjet më të mira: ISS **148 / 148** (−0.98856), JWST **624 / 643** (−0.94714) dhe
Enterprise **1,458 / 1,472** (−0.97765), të gjitha të kontrolluara me kodin zyrtar të ESA-s.
