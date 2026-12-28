from datetime import timedelta
from decimal import Decimal
from random import Random
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import hash_password
from app.db.base import utcnow
from app.db.models import Category, Customer, Equipment, Membership, Movement, Organization, User


def uid(key: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"orderflow.example/demo/{key}")


RENTORA = uid("rentora")
SECOND = uid("workshop")
TEAM = [
    ("Алексей Воронов", "owner"),
    ("Мария Лебедева", "manager"),
    ("Илья Миронов", "employee"),
    ("Анна Орлова", "administrator"),
    ("Роман Беляев", "manager"),
    ("Ольга Соколова", "manager"),
    ("София Панова", "manager"),
    ("Андрей Сафонов", "employee"),
    ("Никита Носов", "employee"),
    ("Кирилл Волков", "warehouse"),
    ("Денис Климов", "warehouse"),
    ("Виктор Нестеров", "warehouse"),
    ("Валерия Шилова", "warehouse"),
    ("Артём Кузнецов", "courier"),
    ("Алина Селезнёва", "courier"),
    ("Сергей Белов", "courier"),
    ("Михаил Остров", "courier"),
    ("Елена Полякова", "employee"),
    ("Пётр Ветров", "employee"),
    ("Егор Громов", "warehouse"),
]

# Each category has eleven different models or tools, in the same order as its tariffs.
CATALOG = [
    (
        "GEN",
        "Генераторы",
        "Бензогенератор 5 кВт|Дизельный генератор 8 кВт|Генератор 3 кВт|ДГУ 30 кВт|Инверторный генератор 2 кВт|Генератор 10 кВт|Мини-электростанция 15 кВт|ДГУ 60 кВт|ДГУ 100 кВт|Генератор 220 В|Газовый генератор 6 кВт",
        [2500, 3100, 1850, 6400, 1350, 3900, 4500, 8200, 10800, 1400, 2400],
    ),
    (
        "BLD",
        "Строительное оборудование",
        "Виброплита 90 кг|Бетономешалка 180 л|Вышка-тура 6 м|Леса рамные|Вибротрамбовка|Глубинный вибратор|Алмазная буровая установка|Затирочная машина|Нарезчик швов|Тепловая пушка 9 кВт|Лазерный нивелир",
        [1650, 1000, 1300, 620, 1700, 800, 2300, 2100, 1800, 1150, 660],
    ),
    (
        "PWR",
        "Электроинструмент",
        "Перфоратор SDS Max|Шуруповёрт 18 В|Шлифмашина 125 мм|Пила циркулярная|Отбойный молоток|Дрель ударная|Лобзик электрический|Рубанок 82 мм|Торцовочная пила|Штроборез|Фрезер 1200 Вт",
        [980, 550, 450, 690, 1200, 460, 470, 510, 990, 1200, 720],
    ),
    (
        "CLN",
        "Клининг",
        "Моющий пылесос|Поломоечная машина|Парогенератор|Мойка высокого давления|Промышленный пылесос|Экстрактор для ковров|Роторная машина|Сушилка для пола|Подметальная машина|Пароочиститель|Дисковая машина",
        [900, 2500, 980, 1100, 750, 1290, 1600, 600, 1750, 700, 1400],
    ),
    (
        "LGT",
        "Освещение",
        "Световая мачта 6 м|LED-прожектор 100 Вт|Студийный свет 300 Вт|Кольцевой свет|Светодиодная панель|Поворотная голова|Сценический прожектор|Световой комплект RGB|Аварийный фонарь|Световой шар|Уличная гирлянда 30 м",
        [3700, 320, 1350, 410, 590, 1600, 1100, 2300, 300, 1450, 450],
    ),
    (
        "EVT",
        "Мероприятия",
        "Акустика 1200 Вт|Пульт 12 каналов|Радиомикрофон|Комплект звука|Проектор 5000 лм|Шатёр 6 × 3 м|Сценический подиум|Мобильный экран|Стойка для акустики|Складной стол|Обогреватель для террасы",
        [2800, 1600, 990, 4100, 2100, 2550, 1900, 940, 380, 420, 1300],
    ),
    (
        "AIR",
        "Компрессоры",
        "Компрессор 50 л|Компрессор 100 л|Компрессор винтовой|Пневмогайковёрт|Пневмомолоток|Компрессор 24 л|Безмасляный компрессор|Воздуходувка|Пескоструйный аппарат|Краскопульт|Пневмостеплер",
        [860, 1200, 3700, 590, 710, 620, 880, 500, 1300, 420, 390],
    ),
    (
        "WLD",
        "Сварочное оборудование",
        "Инвертор 200 А|Полуавтомат MIG|Плазморез|Инвертор 160 А|Аппарат TIG|Маска сварочная|Сварочный выпрямитель|Сварочный стол|Станция пайки|Аппарат для сварки труб|Генератор сварочный",
        [820, 1600, 1950, 610, 1750, 230, 1450, 810, 450, 590, 3200],
    ),
]


async def people(
    db: AsyncSession, org: Organization, rng: Random
) -> tuple[list[Membership], list[Customer]]:
    beginning = utcnow() - timedelta(days=250)
    users = []
    members = []
    password = await hash_password(settings.demo_password) if settings.demo_password else None
    for i, (name, role) in enumerate(TEAM):
        key = role if i < 3 else f"user{i}"
        users.append(
            User(
                id=uid(key),
                email=f"{key}@rentora.example.com",
                name=name,
                created_at=beginning,
                password_hash=password if i < 3 else None,
            )
        )
        members.append(
            Membership(
                id=uid("member" + key),
                org_id=org.id,
                user_id=users[-1].id,
                role=role,
                available=i != 19,
                created_at=beginning,
                specializations=[CATALOG[i % 8][1], CATALOG[(i + 2) % 8][1]],
                schedule={
                    "days": list(range(7)) if i % 4 == 2 else list(range(5)),
                    "start": "00:00" if i % 4 == 2 else "09:00",
                    "end": "23:59" if i % 4 == 2 else "18:00",
                },
            )
        )
    db.add_all(users)
    await db.flush()
    db.add_all(members)
    await db.flush()
    customers = []
    first = [
        "Максим",
        "Кирилл",
        "Даниил",
        "Николай",
        "Лев",
        "Илья",
        "Артём",
        "Роман",
        "Тимур",
        "Матвей",
        "Сергей",
        "Вадим",
    ]
    female = [
        "Елена",
        "Алиса",
        "Марина",
        "Алёна",
        "Вера",
        "Олеся",
        "Ирина",
        "Яна",
        "Анна",
        "Лилия",
        "София",
        "Ева",
    ]
    last = [
        "Голубев",
        "Лазарев",
        "Морозов",
        "Соловьёв",
        "Рыбаков",
        "Орехов",
        "Озеров",
        "Климов",
        "Быков",
        "Смирнов",
        "Миронов",
        "Андреев",
        "Фролов",
        "Власов",
        "Волков",
        "Львов",
        "Малышев",
        "Рябов",
        "Астахов",
        "Никитин",
    ]
    firms = [
        "Вектор",
        "Север",
        "Маяк",
        "Сфера",
        "Берег",
        "Горизонт",
        "Модуль",
        "Контур",
        "Полюс",
        "Орион",
        "Форма",
        "Ритм",
    ]
    managers = [m for m in members if m.role == "manager"]
    for i in range(180):
        name = (female if i % 2 else first)[i % 12]
        family = last[i // 12] + ("а" if i % 2 else "")
        company = (
            f"ООО «{firms[i % 12]} {['Проект', 'Монтаж', 'Строй', 'Сервис', 'Сцена'][i % 5]}»"
            if i % 3
            else ""
        )
        registered = beginning + timedelta(days=rng.randrange(50 if i < 120 else 248))
        customers.append(
            Customer(
                id=uid(f"client{i}"),
                org_id=org.id,
                name=name,
                last_name=family,
                company=company,
                email=f"client-{i + 1}@rentora.example.com",
                phone=f"+7000{i + 1:07d}",
                source=rng.choice(["telegram", "web", "import", "api"]),
                notes="Демо-карточка Rentora",
                addresses=[f"г. Примерск, ул. Сосновая, д. {i + 1}"],
                manager_id=rng.choice(managers).id,
                tags=[
                    "B2B" if company else "B2C",
                    rng.choice(["Монтаж", "Сцена", "Подрядчик", "Стройка"]),
                ],
                status="vip" if i % 7 == 0 else "active",
                created_at=registered,
                last_activity=registered,
            )
        )
    guest = User(
        id=uid("customer"),
        name=f"{customers[0].name} {customers[0].last_name}",
        email="customer@rentora.example.com",
        password_hash=password,
        created_at=customers[0].created_at,
    )
    db.add_all(customers)
    db.add(guest)
    await db.flush()
    db.add(
        Membership(org_id=org.id, user_id=guest.id, role="customer", customer_id=customers[0].id)
    )
    await db.flush()
    return members, customers


async def inventory(db: AsyncSession, org: Organization, rng: Random) -> list[Equipment]:
    beginning = utcnow() - timedelta(days=240)
    catalog = []
    for code, category, names, prices in CATALOG:
        kind = Category(id=uid(code), org_id=org.id, name=category, created_at=beginning)
        db.add(kind)
        await db.flush()
        for i, (name, amount) in enumerate(zip(names.split("|"), prices, strict=True), start=1):
            sku = f"{code}-{i:03d}"
            weekly = {"GEN-001": 14000, "GEN-002": 17500}.get(sku, amount * 6)
            single = i == 11
            item = Equipment(
                id=uid(sku),
                org_id=org.id,
                category_id=kind.id,
                name=name,
                sku=sku,
                created_at=beginning,
                daily_rate=Decimal(amount),
                weekly_rate=Decimal(weekly),
                deposit=Decimal(amount * 3),
                location=f"Склад {1 if i < 8 else 2} · {code}-{i}",
                quantity=1 if single else rng.randint(8, 16),
                serial_number=f"RT-{code}-0011" if single else None,
                status="maintenance" if single and code in ("PWR", "WLD") else "available",
                description=f"{category}. Выдача по комплектовочной ведомости, проверка при возврате.",
                specs={"Серия": code, "Комплект": "Оборудование, инструкция, кейс"},
                last_service=utcnow().date() - timedelta(days=rng.randint(8, 65)),
            )
            catalog.append(item)
    db.add_all(catalog)
    await db.flush()
    db.add_all(
        [
            Movement(
                org_id=org.id,
                equipment_id=item.id,
                quantity=item.quantity,
                kind="stock",
                created_at=beginning,
            )
            for item in catalog
        ]
    )
    await db.flush()
    return catalog
