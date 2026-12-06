# Шпаргалка к защите

## 1. Сценарий демо (5–7 минут)

Утром в день защиты: `python scripts/init_db.py`, затем `python -m hms`.
Seed кладёт приёмы `doctor1` на сегодня, поэтому данные должны быть свежими.

1. **Вход** под `patient1@mail.uz` (пароль `password123`). Скажи: «один вход для всех ролей,
   пользователь ищется в хэш-таблице по email за O(1), пароль сравнивается по хэшу».
2. **Пациент → Book a visit.** Выбери отделение, врача, дату. Скажи: «свободные слоты — это запрос Q1,
   generate_series минус занятые». Запишись.
3. **R1 вживую.** Открой ту же дату во второй вкладке и выбери тот же слот → ошибка.
   Скажи про две защиты (проверка в Python + уникальный индекс в БД, race condition).
4. **Врач** `doctor1@hospital.uz` → синяя карточка «Next patient». Скажи: «очередь — это min-heap
   по времени приёма».
5. **Start visit** → введи диагноз, в рецепте набери «Am» → подсказки. Скажи: «это trie, каждое
   нажатие — поиск префикса в памяти, без запроса к БД». Нажми **Complete visit**. Скажи: «диагноз,
   рецепты и смена статуса записываются в одной транзакции».
6. **Регистратура** `reception1@hospital.uz` → набери в поиске 2–3 буквы, результаты появятся сразу.
   Зарегистрируй пациента, а потом попробуй тот же email ещё раз → «already registered».
7. **Админ** `admin@hospital.uz` → дашборд: Q4 (столбики), Q6 (рейтинг с одинаковыми местами),
   «Running out soon» (min-heap). Medicines → поставь остаток `-5` → ошибка от CHECK в базе.
8. Если попросят тесты: `python tests/test_ds.py`, `python tests/test_app.py`,
   `psql ... -f sql/tests_sql.sql`.

## 2. Где что лежит

### Бизнес-правила

| Правило | Где в БД | Где в коде |
|---|---|---|
| R1 нет двойной записи | `sql/schema.sql`: `uq_doctor_slot`, partial unique index `where status <> 'cancelled'` | `routes/booking.py`: проверка Q1 + `except UniqueViolation` |
| R2 приём в рабочие часы | `schema.sql`: триггер `trg_working_hours` → функция `check_working_hours()` | Q1 генерирует слоты только в рабочих часах |
| R3 один диагноз на визит | `diagnosis.appointment_id unique` | `queries.complete_visit()` проверяет статус, `routes/doctor.py` ловит `UniqueViolation` |
| R4 лекарство один раз в рецепте, дни > 0, остаток ≥ 0 | `unique (diagnosis_id, medicine_id)`, `check (duration_days > 0)`, `check (stock_qty >= 0)` | `doctor.read_prescriptions()` (HashTable против дублей), `admin.set_stock()` ловит `CheckViolation` |
| R5 M:N диагноз ↔ лекарство | таблица `prescription` | `queries.complete_visit()` |
| R6 каждый видит только своё | — | `access.require_role()` берёт id из сессии; в SQL стоит `where patient_id = %s` / `doctor_id = %s`; `doctor_has_patient()` |

### Запросы

| | Что делает | Функция в `queries.py` | Где на сайте |
|---|---|---|---|
| Q1 | свободные слоты врача на день | `free_slots` | запись на приём |
| Q2 | расписание врача на день | `doctor_schedule` | расписание врача |
| Q3 | история пациента | `patient_history` + `group_visits` | кабинет, история, карта пациента |
| Q4 | визиты по отделениям и месяцам | `visits_per_department` | дашборд |
| Q5 | лекарства с низким остатком | `low_stock` | (тот же результат даёт min-heap на дашборде) |
| Q6 | загрузка врачей, `rank()` | `doctor_workload` | дашборд |

### Тесты

| | Файл |
|---|---|
| T1–T4 + R2 (ограничения БД) | `sql/tests_sql.sql`, всё в транзакции с `rollback` |
| T5 (запись → приём → диагноз → рецепт → история) | `tests/test_app.py` |
| Структуры данных | `tests/test_ds.py` |

### Структуры данных

| Структура | Где используется |
|---|---|
| HashTable | `indexes.users` (вход), `indexes.patients`, `indexes.medicines`; проверка дублей в рецепте; фильтр «мои пациенты»; **дети каждого узла Trie** |
| MinHeap | `routes/doctor.home()` (очередь), `routes/admin.running_out()` (остатки) |
| Trie | `indexes.medicine_names` (`/api/medicines`), `indexes.patient_names` (`/api/patients`, поиск у врача) |

## 3. Как проходит запрос (если спросят архитектуру)

```
браузер → Flask route (routes/*.py)
            ├─ require_role()           проверка роли и R6
            ├─ indexes.* (в памяти)     быстрые чтения: вход, поиск, подсказки
            └─ queries.* → db.query()   SQL с параметрами %s → PostgreSQL
          → render_template()            HTML (Jinja2) → браузер
```

## 4. Вопросы по базам данных

**Why a partial unique index and not a plain UNIQUE for R1?**
A plain unique would also block cancelled rows, so a cancelled slot could never be booked again.
The partial index only covers rows `where status <> 'cancelled'`.

**Why is R2 a trigger and not a CHECK?**
A CHECK can only see the row itself. The working hours live in another table (`doctor`),
so we need a trigger that reads the doctor row before insert/update.

**What if two patients press "book" at the same moment?** *(race condition)*
Both pass the Python check, because the slot was free when each of them read it. The unique index
lets only the first insert through. The second gets `UniqueViolation`, and we show a message.
Only the database can guarantee this atomically.

**Why a transaction in `complete_visit`?**
Diagnosis + prescriptions + status change must all happen or none (atomicity). If one prescription
fails, nothing is saved. `select ... for update` locks the visit row, so two tabs cannot complete
the same visit at once.

**How do you prevent SQL injection?**
All values go as parameters (`%s`), never through f-strings. psycopg sends them separately from the SQL text.

**How are passwords stored?**
Only a salted hash (`werkzeug.security.generate_password_hash`). At login we hash the input and compare.

**Normalization?**
3NF: every non-key column depends only on the key. Example: the doctor's department name is not stored
in `appointment`, only `doctor_id`. M:N between diagnosis and medicine goes through `prescription`.

**INNER vs LEFT JOIN in Q3 / Q6?**
Q3: `join diagnosis` keeps only completed visits; `left join prescription` keeps visits without medicines.
Q6: `left join appointment` with the conditions inside `on`, so doctors with zero visits stay in the list
with 0. If the condition were in `where`, they would disappear.

**`rank()` vs `dense_rank()`?**
With ties 18, 11, 11, 10: rank gives 1, 2, 2, 4; dense_rank gives 1, 2, 2, 3. We use rank.

**Why group rows in Python (`group_visits`) instead of one query per visit?**
One query with joins plus one O(n) pass. One query per visit would be the N+1 problem.

## 5. Вопросы по структурам данных

**Why do you need a trie if PostgreSQL has `like 'para%'`?**
`like` is a network round trip to the database on every key press. The trie answers in memory in O(L),
where L is the prefix length, and does not depend on how many medicines there are.
The cost is memory. It is a speed vs memory trade-off.

**Why a heap if SQL already has `order by`?** *(Q5 / doctor queue)*
`order by` sorts everything again on every request. The heap gives the minimum in O(1) and each next
one in O(log n), and supports adding a late booking in O(log n) without re-sorting. For the top-k
lowest stocks, that is O(k log n) instead of sorting all n. On the dashboard the heap gives the same
five medicines as Q5, and this is checked in the tests.

**How does your hash table handle collisions?**
Separate chaining: each bucket is a list of `[key, value]` pairs. Hash is polynomial
`h = h * 31 + ord(ch)` mod capacity.

**When does it resize and why?**
When size / capacity > 0.75, the capacity doubles and every key is re-inserted (rehash), because
the bucket index depends on the capacity. One resize is O(n), but on average put stays O(1) (amortized).

**Worst case of the hash table?**
All keys in one bucket → O(n) per lookup. A good hash function and resizing make this unlikely.

**Heap: index formulas?**
Array-based: parent `(i - 1) // 2`, children `2i + 1` and `2i + 2`. Push = append + sift up,
pop = swap root with last, remove, sift down. Both O(log n), because the tree height is log n.

**Why is the trie built on your hash table?**
Every node can have any characters as children (letters, spaces, digits). A hash table gives O(1)
lookup of the next character without a fixed 26-letter array, and it reuses our own structure.

**How do you search patients by last name?**
Every word of the name is inserted into the trie separately ("Joseph", "Clark"), so a prefix of either
word finds the patient. Duplicates are removed with a hash table of seen ids.

**What happens to the in-memory structures when data changes?**
Every write goes to PostgreSQL first, then the index is updated in the same request
(`indexes.add_patient`, `add_medicine`, stock update). PostgreSQL stays the source of truth;
after a restart everything is rebuilt from `select`.

## 6. Честные ограничения (лучше назвать самому)

- Индексы живут в памяти одного процесса. Если запустить несколько процессов сервера, каждый держит
  свою копию. Для учебного проекта с одним процессом это нормально; в продакшене нужен общий кэш
  или поиск внутри БД (например, `pg_trgm`).
- Если менять данные прямо в базе мимо сайта (psql, seed), нужно перезапустить приложение.
- Остаток лекарства не уменьшается при выписке рецепта: в схеме из proposal у рецепта нет количества.
- Деплой на Oracle Cloud из proposal не делали, демо идёт локально.
