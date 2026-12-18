# Работа парка развлечений с аттракционами

Учебный прототип. Python и Java работают с общей базой SQLite. Все данные демонстрационные, время в командах указано в секундах Unix.

## Подготовка

Распакуйте ZIP и откройте PowerShell в папке проекта — там, где находятся папки `python`, `java` и `tests`.

Для Python нужны Python 3.10+ и SQLite 3.37+ в модуле `sqlite3`. Для Java нужны JDK 21. Проверьте версии:

```powershell
py --version
java -version
javac -version
```

Если команда `py` недоступна, замените `py` на `python`. Для компиляции Java команда `javac -version` должна показать JDK 21.

## 1. Запуск Python

### Проверка командной версии

Создайте новую базу и выполните демонстрационные обращения:

```powershell
py python/park.py park.db init
py python/park.py park.db admit request-1 1 1 OK 120 1750000000
py python/park.py park.db admit request-2 1 1 LOW 119 1750000000
py python/park.py park.db summary 1 1749999999 1750000001
py python/park.py park.db status 1 MAINTENANCE 1750000001
```

Ожидаемый результат: `ADMITTED`, затем `HEIGHT_TOO_LOW`, сводка `ADMITTED=1 REFUSED=1`. Команда `init` предназначена для новой базы; для повторного примера используйте другое имя файла.

### Запуск оконного интерфейса

```powershell
py python/park_gui.py
```

Откроется GUI и создастся база `park-gui.db`. Нажмите «Проверить допуск» с исходными полями, затем проверьте отказ с билетом `LOW` и ростом `119`. Во вкладке «Сводка» для первого аттракциона должно быть по одному допуску и отказу. Для чистого повторного запуска задайте новое имя базы, например `py python/park_gui.py gui-check.db`.

## 2. Запуск Java

Java использует ту же схему SQLite. Поэтому сначала создайте для неё новую учебную базу средствами Python:

```powershell
py python/park.py java-check.db init
```

Загрузите необходимые библиотеки в папку проекта:

```powershell
New-Item -ItemType Directory -Force build/classes | Out-Null
New-Item -ItemType Directory -Force build/lib | Out-Null
curl.exe -fL "https://repo.maven.apache.org/maven2/org/xerial/sqlite-jdbc/3.49.1.0/sqlite-jdbc-3.49.1.0.jar" -o "build/lib/sqlite-jdbc.jar"
curl.exe -fL "https://repo.maven.apache.org/maven2/org/slf4j/slf4j-api/2.0.17/slf4j-api-2.0.17.jar" -o "build/lib/slf4j-api.jar"
curl.exe -fL "https://repo.maven.apache.org/maven2/org/slf4j/slf4j-nop/2.0.17/slf4j-nop-2.0.17.jar" -o "build/lib/slf4j-nop.jar"
```

Скомпилируйте Java-код и выполните две проверки:

```powershell
javac --release 21 -encoding UTF-8 -d build/classes java/Park.java
java -cp "build/classes;build/lib/*" Park java-check.db admit request-1 1 1 OK 120 1750000000
java -cp "build/classes;build/lib/*" Park java-check.db admit request-2 1 1 LOW 119 1750000000
java -cp "build/classes;build/lib/*" Park java-check.db summary 1 1749999999 1750000001
```

Ожидаемый результат: `ADMITTED`, `HEIGHT_TOO_LOW`, затем `ADMITTED=1 REFUSED=1`. Если появится ошибка `No suitable driver found`, проверьте, что три JAR-файла загрузились в `build/lib`. Если появится ошибка об отсутствующей таблице, инициализируйте новую базу командой Python выше. При повторном прохождении примера используйте новое имя базы.

## 3. Запуск тестов

Сначала выполните тесты Python:

```powershell
py -m unittest discover -s tests -v
```

Чтобы запустить также интеграционный тест Java, код которой уже скомпилирован и для которой скачаны библиотеки, задайте переменную среды PowerShell и повторите тесты:

```powershell
$env:PARK_JAVA = 'java -cp "build/classes;build/lib/*" Park'
py -m unittest discover -s tests -v
Remove-Item Env:PARK_JAVA
```

В полном прогоне Java проверяется вместе с Python на общей временной базе. Тесты не изменяют `park.db`. Исходные схемы находятся в `diagrams`, протокол тестирования — в `docs/test-results.txt`.
