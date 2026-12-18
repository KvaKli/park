# Работа парка развлечений с аттракционами

Учебный прототип. Python и Java используют общую схему SQLite. Время в аргументах выражено в секундах Unix. Все исходные данные демонстрационные.

## Оконный интерфейс

Распакуйте ZIP и откройте PowerShell в папке проекта. Нужен Python 3.10+ с Tkinter и SQLite 3.37+. В стандартной установке Python для Windows Tkinter обычно уже есть.

```powershell
py python/park_gui.py
```

При первом запуске создаётся учебная база `park-gui.db`. Для проверки нажмите «Проверить допуск» с исходными полями, затем введите билет `LOW` и рост `119`. Во вкладке «Сводка» для первого аттракциона получится один допуск и один отказ. Во вкладке «Статус аттракциона» можно перевести его на обслуживание и проверить отказ `NOT_OPEN` при новом обращении.

Чтобы повторить сценарий на чистой базе, передайте свободное имя, например `py python/park_gui.py gui-check.db`. Если команда `py` недоступна, используйте `python`.

## Быстрый запуск

Требуются Python 3.10+ и SQLite 3.37+ в модуле sqlite3. Запускать команды из корня проекта.

```bash
python python/park.py park.db init
python python/park.py park.db admit request-1 1 1 OK 120 1750000000
python python/park.py park.db admit request-2 1 1 LOW 119 1750000000
python python/park.py park.db summary 1 1749999999 1750000001
python python/park.py park.db status 1 MAINTENANCE 1750000001
```

Команда init предназначена для нового файла. Для повторного прохождения примера укажите другое имя базы. Код билета чувствителен к регистру. Повтор с тем же идентификатором обращения требует совпадения всех пяти остальных аргументов. Сводка использует полуоткрытый интервал и учитывает зарегистрированные решения о допуске.

## Реализация на Java

Требуются JDK 21, SQLite JDBC 3.49.1.0, SLF4J API 2.0.17 и SLF4J NOP 2.0.17. Ниже команды для bash (Linux/macOS). В Windows разделитель classpath — точка с запятой.

```bash
mkdir -p build/classes build/lib
curl -fL https://repo.maven.apache.org/maven2/org/xerial/sqlite-jdbc/3.49.1.0/sqlite-jdbc-3.49.1.0.jar -o build/lib/sqlite-jdbc.jar
curl -fL https://repo.maven.apache.org/maven2/org/slf4j/slf4j-api/2.0.17/slf4j-api-2.0.17.jar -o build/lib/slf4j-api.jar
curl -fL https://repo.maven.apache.org/maven2/org/slf4j/slf4j-nop/2.0.17/slf4j-nop-2.0.17.jar -o build/lib/slf4j-nop.jar
javac --release 21 -encoding UTF-8 -d build/classes java/Park.java
java -cp 'build/classes:build/lib/*' Park park.db admit request-1 1 1 OK 120 1750000000
java -cp 'build/classes:build/lib/*' Park park.db summary 1 1749999999 1750000001
```

На базе из первого примера повтор request-1 возвращает ADMITTED, а сводка показывает один допуск и один отказ. Java поддерживает admit, status и summary. Инициализация учебных данных выполняется общей схемой командой Python init.

### Windows (PowerShell)

Команды запускайте из корня распакованного проекта. Нужны JDK 21 и Python 3.10+. Проверьте версии командами `java -version` и `javac -version`. Если `javac` не распознаётся, установите JDK 21. Для нового примера используйте отдельное имя базы:

```powershell
py python/park.py java-check.db init

New-Item -ItemType Directory -Force build/classes | Out-Null
New-Item -ItemType Directory -Force build/lib | Out-Null
curl.exe -fL "https://repo.maven.apache.org/maven2/org/xerial/sqlite-jdbc/3.49.1.0/sqlite-jdbc-3.49.1.0.jar" -o "build/lib/sqlite-jdbc.jar"
curl.exe -fL "https://repo.maven.apache.org/maven2/org/slf4j/slf4j-api/2.0.17/slf4j-api-2.0.17.jar" -o "build/lib/slf4j-api.jar"
curl.exe -fL "https://repo.maven.apache.org/maven2/org/slf4j/slf4j-nop/2.0.17/slf4j-nop-2.0.17.jar" -o "build/lib/slf4j-nop.jar"

javac --release 21 -encoding UTF-8 -d build/classes java/Park.java
java -cp "build/classes;build/lib/*" Park java-check.db admit request-1 1 1 OK 120 1750000000
java -cp "build/classes;build/lib/*" Park java-check.db admit request-2 1 1 LOW 119 1750000000
java -cp "build/classes;build/lib/*" Park java-check.db summary 1 1749999999 1750000001
```

Ожидаемый результат: `ADMITTED`, затем `HEIGHT_TOO_LOW`, затем `ADMITTED=1 REFUSED=1`. При ошибке `No suitable driver found` проверьте, что три JAR-файла загрузились в `build/lib`. Для повторного прохождения примера используйте новое имя базы данных.

## Проверки

```bash
python -m unittest discover -s tests -v
PARK_JAVA="java -cp build/classes:build/lib/* Park" python -m unittest discover -s tests -v
```

В первой команде интеграционный тест Java пропускается. Во второй выполняются все проверки. SQL-ограничения проверяются на временных базах, а тесты не изменяют park.db. Исходные схемы находятся в diagrams, протокол тестирования — в docs/test-results.txt.
