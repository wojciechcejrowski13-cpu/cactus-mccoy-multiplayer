# Shadowgate Online 3.3

Usługa obsługuje wspólną listę pokoi, przesyłanie map, pozycje i wyniki wyścigu oraz równoczesną edycję. Zawiera wyłącznie kod serwera i definicje typów. Aby grać przez internet, właściciel wdraża tę paczkę raz. Pozostali gracze potrzebują tylko gry 3.3 i tego samego adresu HTTPS.

## Aktualizacja istniejącej usługi

Rozpakuj ZIP i umieść wszystkie osiem plików w katalogu głównym tego samego repozytorium na gałęzi main. Zastąp poprzednie wersje i zatwierdź zmiany. Sprawdź, czy obok server.py znajduje się room32.py. Zaczekaj na Live dla nowego commitu. W /health powinno pojawić się shadowgate-33. Adres gry pozostaje bez zmian. Starsze klienty mają osobną listę pokoi. Aktualizacja zamyka trwające sesje.

Wersja 3.3 dodaje synchronizację sekretów, kodów, podrzuceń i statystyk. Nazwa modułu room32.py pozostaje bez zmian. Serwer przekazuje zmiany świata, trafienia i dane o ruchu. Część symulacji nadal wykonują klienci. Pokoje nie zapewniają zabezpieczeń turniejowych ani trwałego zapisu kampanii.

## Pierwsze wdrożenie na Render

1. Rozpakuj ZIP. Umieść jego zawartość w głównym katalogu nowego repozytorium na GitHub. Pliki Dockerfile, room32.py, server.py, schema.py, types.json i render.yaml muszą leżeć obok siebie. Nie wysyłaj tam gry ani zapisów.
2. Wejdź na https://dashboard.render.com/ i połącz repozytorium przez New → Blueprint. Potwierdź wybraną usługę i sprawdź plan. Plik render.yaml wskazuje plan free. Jeśli nie jest dostępny na Twoim koncie, przed wyborem innego sprawdź opłaty. Alternatywnie wybierz New → Web Service, to repozytorium i środowisko Docker. Liczba instancji ma wynosić 1. Ścieżka kontroli stanu to /health.
3. Po wdrożeniu otwórz adres usługi z końcówką /health. Powinien pojawić się JSON z nazwą shadowgate-33. Gdy uśpiona usługa się uruchamia, poczekaj na ten wynik.
4. Skopiuj adres HTTPS bez /health. W grze wybierz Graj → Multiplayer. Wklej adres w górne pole i kliknij Połącz. Ten sam adres podaj pozostałym graczom. Nie wpisuj adresu panelu administracyjnego, adresu repozytorium ani klucza API.
5. Opcjonalnie wykonaj z komputera z Pythonem 3 polecenie python smoke.py https://ADRES-USLUGI. Test tworzy tymczasowy pokój z losowym hasłem, sprawdza jego widoczność, wejście drugiego klienta i przesłanie edycji, następnie opuszcza pokój. Nie wymaga instalacji gry.

Dokumentacja hostingu

- https://render.com/docs/web-services
- https://render.com/docs/blueprint-spec
- https://render.com/docs/free

## Inny hosting

Uruchom Dockerfile w usłudze kontenerowej z publicznym HTTPS. Serwer odczytuje PORT, domyślnie 8080. Przekazuj do niego POST /v1 i GET /health. Na własnym VPS z reverse proxy możesz zbudować obraz poleceniem docker build -t shadowgate33 . i uruchomić docker run -d --restart unless-stopped -p 127.0.0.1:8080:8080 shadowgate33. Skieruj publiczną domenę z TLS na port 8080 tego hosta przez reverse proxy. Nie wystawiaj portu HTTP bez TLS. Ustaw TRUST_PROXY=1 tylko za proxy, które ustawia lub dopisuje rzeczywisty adres klienta na końcu X-Forwarded-For. W przeciwnym razie pozostaw domyślne 0.

## Zasady działania

- Jeden proces Gunicorn z wieloma wątkami. Nie włączaj kilku replik ani wielu procesów roboczych. Katalog działa w pamięci, restart serwera zamyka pokoje. Po wdrożeniu nowej wersji wszyscy dołączają ponownie.
- Maksymalnie 100 pokoi, 8 osób w każdym. Po 35 sekundach bez odświeżenia klient wypada z pokoju przy kolejnym żądaniu. Pokój znika po odejściu ostatniej osoby. Nazwy pokoi i plansz oraz liczba uczestników są widoczne również dla pokoi na hasło. Używaj osobnego hasła do gry. Nie podawaj w nicku danych osobowych.
- Uczestnicy dostają treść mapy i mogą ją zachować. W edycji wszyscy mają takie same uprawnienia. Kopię zapisuj regularnie. Treści projektów publicznych nie są moderowane. Do pracy z zaufanymi znajomymi wybierz prywatny pokój.
- Gracze przesyłają stan postaci. Wyścig liczy czas od pierwszej synchronizacji gracza do zgłoszenia ukończenia. Rozgrywka ma charakter towarzyski. Serwer nie symuluje fizyki i nie weryfikuje prawdziwości wyniku.
- Limity rozmiaru dotyczą JSON przesyłanego przez /v1. Limit wynosi 512 KiB na żądanie. Poziom ma maksymalnie 500 elementów. Gra pomija osadzoną muzykę. Pliki użytkowników nie są uruchamiane jako kod. Ochrona publicznej usługi przed nadużyciami wymaga też limitów po stronie hostingu.
