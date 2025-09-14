import json
import sqlite3
import pandas as pd
import matplotlib.pyplot as plt
from datetime import datetime, timedelta
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.prompt import Prompt, Confirm
from rich.text import Text
import os

console = Console()

class BudgetTracker:
    def __init__(self):
        # DB
        self.db_file = "budget.db"
        self.conn = sqlite3.connect(self.db_file)
        self.cur = self.conn.cursor()
        self.current_user = None         # id пользователя
        self.current_username = None     # логин (строка)

        self._init_db()

        # Категории
        self.categories = {
            "1": "🍔 Еда",
            "2": "🚗 Транспорт",
            "3": "⚽ Спорт",
            "4": "🎮 Игры/Развлечения",
            "5": "👕 Одежда",
            "6": "📚 Образование",
            "7": "🏥 Здоровье",
            "8": "🎁 Подарки",
            "9": "💡 Другое"
        }

    # ---------- БД ----------
    def _init_db(self):
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE,
                password TEXT
            )
        """)
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                date TEXT NOT NULL,
                type TEXT CHECK(type IN ('доход','расход')) NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                description TEXT,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)
        self.conn.commit()

    # ---------- Пользователи ----------
    def register_user(self):
        username = Prompt.ask("👤 Введите имя пользователя")
        password = Prompt.ask("🔑 Введите пароль", password=True)
        try:
            self.cur.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (username, password)
            )
            self.conn.commit()
            console.print("✅ Пользователь зарегистрирован!", style="green")
        except sqlite3.IntegrityError:
            console.print("❌ Такой пользователь уже существует!", style="red")

    def login_user(self):
        while True:
            username = Prompt.ask("👤 Логин")
            password = Prompt.ask("🔑 Пароль", password=True)
            self.cur.execute(
                "SELECT id FROM users WHERE username=? AND password=?",
                (username, password)
            )
            row = self.cur.fetchone()
            if row:
                self.current_user = row[0]
                self.current_username = username
                console.print(f"✅ Добро пожаловать, {username}!", style="green")
                return True
            else:
                console.print("❌ Неверный логин или пароль", style="red")
                if not Confirm.ask("Попробовать снова?"):
                    return False

    # ---------- Заметки (пер-пользовательский JSON) ----------
    def load_notes(self):
        """Загружает заметки текущего пользователя из notes.json"""
        if not self.current_username:
            return []
        path = "notes.json"
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data.get(self.current_username, [])
        return []

    def save_notes(self, notes):
        """Сохраняет заметки текущего пользователя в notes.json"""
        if not self.current_username:
            console.print("⚠ Сначала войдите в аккаунт!", style="red")
            return
        path = "notes.json"
        data = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        data[self.current_username] = notes
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ---------- Хелперы по транзакциям ----------
    def _require_login(self):
        if not self.current_user:
            console.print("⚠ Сначала войдите в систему!", style="red")
            return False
        return True

    def _fetch_df(self, period="все"):
        """Возвращает DataFrame транзакций текущего пользователя с фильтром по периоду"""
        if not self._require_login():
            return pd.DataFrame()

        params = [self.current_user]
        where = "WHERE user_id=?"
        if period != "все":
            now = datetime.now()
            if period == "день":
                start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            elif period == "неделя":
                start = now - timedelta(days=7)
            elif period == "месяц":
                start = now - timedelta(days=30)
            else:
                start = None
            if start:
                where += " AND datetime(date) >= datetime(?)"
                params.append(start.strftime("%Y-%m-%d %H:%M:%S"))

        q = f"SELECT date, type, category, amount, description FROM transactions {where} ORDER BY datetime(date) DESC"
        df = pd.read_sql_query(q, self.conn, params=params)
        return df

    # ---------- UI: категории/добавление ----------
    def show_categories(self):
        console.print("\n📋 Выберите категорию:", style="bold blue")
        for key, value in self.categories.items():
            console.print(f"  {key}. {value}")

    def add_transaction(self):
        if not self._require_login():
            return
        console.print(Panel.fit("💰 Добавление новой записи", style="bold green"))
        t_type = Prompt.ask("Тип", choices=["доход", "расход"], default="расход")
        self.show_categories()
        category_choice = Prompt.ask("Номер категории", choices=list(self.categories.keys()))
        category = self.categories[category_choice]

        # Сумма
        while True:
            try:
                amount = float(Prompt.ask("💵 Сумма"))
                if amount <= 0:
                    console.print("❌ Сумма должна быть больше 0", style="red")
                    continue
                break
            except ValueError:
                console.print("❌ Введите корректную сумму", style="red")

        description = Prompt.ask("📝 Описание (необязательно)", default="")
        date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # Для расхода пишем отрицательное значение
        signed_amount = amount if t_type == "доход" else -amount

        self.cur.execute(
            "INSERT INTO transactions (user_id, date, type, category, amount, description) VALUES (?, ?, ?, ?, ?, ?)",
            (self.current_user, date, t_type, category, signed_amount, description)
        )
        self.conn.commit()
        console.print("✅ Транзакция сохранена!", style="green")

    # ---------- Отчёты ----------
    def show_balance(self):
        if not self._require_login():
            return
        df = self._fetch_df("все")
        if df.empty:
            console.print("❌ Нет данных для отображения", style="red")
            return
        total_income = df.loc[df["amount"] > 0, "amount"].sum()
        total_expense = -df.loc[df["amount"] < 0, "amount"].sum()  # делаем положительным
        balance = total_income - total_expense

        table = Table(title="💰 Финансовый баланс")
        table.add_column("Показатель", style="cyan")
        table.add_column("Сумма", style="magenta", justify="right")
        table.add_row("📈 Общий доход", f"+{total_income:,.0f} ₸")
        table.add_row("📉 Общий расход", f"-{total_expense:,.0f} ₸")
        table.add_row("💎 Баланс", f"{balance:+,.0f} ₸",
                      style="bold green" if balance >= 0 else "bold red")
        console.print(table)

    def show_history(self):
        if not self._require_login():
            return
        period = Prompt.ask("Выберите период", choices=["все", "день", "неделя", "месяц"], default="все")
        df = self._fetch_df(period)
        if df.empty:
            console.print("❌ Нет данных за выбранный период", style="red")
            return

        table = Table(title=f"📊 История транзакций — {period}")
        table.add_column("Дата", style="cyan")
        table.add_column("Тип", style="yellow")
        table.add_column("Категория", style="green")
        table.add_column("Сумма", style="magenta", justify="right")
        table.add_column("Описание", style="white")

        for _, row in df.head(200).iterrows():  # показываем последние записи
            amount_str = f"{row['amount']:+,.0f} ₸"
            amount_style = "green" if row["amount"] > 0 else "red"
            table.add_row(
                str(row["date"])[:16],
                row["type"],
                row["category"],
                Text(amount_str, style=amount_style),
                row.get("description") or ""
            )
        console.print(table)

    def show_category_stats(self):
        if not self._require_login():
            return
        df = self._fetch_df("все")
        if df.empty:
            console.print("❌ Нет данных для отображения", style="red")
            return
        # только расходы
        exp = df[df["amount"] < 0].copy()
        if exp.empty:
            console.print("❌ Нет расходов для анализа", style="red")
            return
        exp["abs_amount"] = exp["amount"].abs()
        stats = exp.groupby("category")["abs_amount"].sum().sort_values(ascending=False)
        total = stats.sum()

        table = Table(title="📈 Расходы по категориям")
        table.add_column("Категория", style="cyan")
        table.add_column("Сумма", style="magenta", justify="right")
        table.add_column("Процент", style="yellow", justify="right")
        for cat, amt in stats.items():
            pct = (amt / total) * 100
            table.add_row(cat, f"{amt:,.0f} ₸", f"{pct:.1f}%")
        console.print(table)

    def create_charts(self):
        if not self._require_login():
            return
        df = self._fetch_df("все")
        if df.empty:
            console.print("❌ Нет данных для графиков", style="red")
            return

        # Круговая: расходы по категориям
        exp = df[df["amount"] < 0].copy()
        if exp.empty:
            console.print("❌ Нет расходов для графика", style="red")
            return
        exp["clean_category"] = exp["category"].apply(lambda s: s.split(' ', 1)[-1])
        cat_stats = exp.groupby("clean_category")["amount"].sum().abs()

        # Линейный: расходы по дням за 14 дней
        df["date_only"] = df["date"].apply(lambda s: str(s)[:10])
        daily = df[df["amount"] < 0].groupby("date_only")["amount"].sum().abs().sort_index()
        daily = daily.tail(14)

        plt.figure(figsize=(12, 5))

        # Подграфик 1
        plt.subplot(1, 2, 1)
        plt.pie(cat_stats.values, labels=cat_stats.index, autopct="%1.1f%%")
        plt.title("Расходы по категориям")

        # Подграфик 2
        plt.subplot(1, 2, 2)
        plt.plot(daily.index.tolist(), daily.values.tolist(), marker="o")
        plt.title("Расходы за последние 14 дней")
        plt.xticks(rotation=45)
        plt.ylabel("Сумма (₸)")

        plt.tight_layout()
        plt.savefig("budget_charts.png", dpi=150, bbox_inches="tight")
        plt.show()
        console.print("✅ Графики сохранены как 'budget_charts.png'", style="green")

    def export_to_csv(self):
        if not self._require_login():
            return
        df = self._fetch_df("все")
        if df.empty:
            console.print("❌ Нет данных для экспорта", style="red")
            return
        df.to_csv("budget_export.csv", index=False, encoding="utf-8")
        console.print("✅ Экспортировано в budget_export.csv", style="green")

    def export_to_excel(self):
        if not self._require_login():
            return
        df = self._fetch_df("все")
        if df.empty:
            console.print("❌ Нет данных для экспорта", style="red")
            return
        df.to_excel("budget_report.xlsx", index=False, engine="openpyxl")
        console.print("✅ Экспортировано в budget_report.xlsx", style="green")

    def delete_transaction(self):
        if not self._require_login():
            return
        q = """
            SELECT id, date, type, category, amount, description
            FROM transactions
            WHERE user_id=?
            ORDER BY datetime(date) DESC
        """
        df = pd.read_sql_query(q, self.conn, params=[self.current_user])
        if df.empty:
            console.print("❌ У вас нет транзакций для удаления", style="red")
            return

        table = Table(title="🗑 Удаление транзакции (показаны последние 20)")
        table.add_column("ID", style="cyan")
        table.add_column("Дата", style="cyan")
        table.add_column("Тип", style="yellow")
        table.add_column("Категория", style="green")
        table.add_column("Сумма", style="magenta", justify="right")
        table.add_column("Описание", style="white")

        for _, row in df.head(20).iterrows():
            amount_str = f"{row['amount']:+,.0f} ₸"
            amount_style = "green" if row["amount"] > 0 else "red"
            table.add_row(
                str(row["id"]),
                str(row["date"])[:16],
                row["type"],
                row["category"],
                Text(amount_str, style=amount_style),
                row.get("description") or ""
            )
        console.print(table)

        tid = Prompt.ask("Введите ID транзакции для удаления")
        try:
            tid = int(tid)
        except ValueError:
            console.print("❌ Неверный ID", style="red")
            return

        if tid not in set(df["id"]):
            console.print("❌ Транзакция с таким ID не найдена среди ваших записей", style="red")
            return

        if not Confirm.ask("Точно удалить?"):
            console.print("Отменено.", style="yellow")
            return

        self.cur.execute("DELETE FROM transactions WHERE id=? AND user_id=?", (tid, self.current_user))
        self.conn.commit()
        console.print("✅ Транзакция удалена!", style="green")


    # ---------- Меню/цикл ----------
    def show_main_menu(self):
        console.clear()
        title = Text("💰 BUDGET TRACKER 💰", style="bold magenta")
        subtitle = Text("Твой личный финансовый помощник", style="cyan")
        console.print(Panel.fit(title, subtitle=subtitle), justify="center")
        console.print()
        for line in [
            "1️⃣  Добавить доход/расход",
            "2️⃣  Показать баланс",
            "3️⃣  История транзакций",
            "4️⃣  Статистика по категориям",
            "5️⃣  Построить графики",
            "6️⃣  Экспорт в Excel",
            "7️⃣  Экспорт в CSV",
            "8️⃣  Удалить транзакцию",
            "9️⃣  Выход",
        ]:
            console.print("  " + line)
        console.print()

    def run(self):
        console.print("🚀 Добро пожаловать в Budget Tracker!", style="bold green")
        if not Confirm.ask("У вас уже есть аккаунт?"):
            self.register_user()
        if not self.login_user():
            return

        while True:
            self.show_main_menu()
            choice = Prompt.ask(
                "Выберите действие",
                choices=[str(i) for i in range(1, 10)],  # 1..9 включительно
                default="1"
            )
            try:
                if choice == "1":
                    self.add_transaction()
                elif choice == "2":
                    self.show_balance()
                elif choice == "3":
                    self.show_history()
                elif choice == "4":
                    self.show_category_stats()
                elif choice == "5":
                    self.create_charts()
                elif choice == "6":
                    self.export_to_excel()
                elif choice == "7":
                    self.export_to_csv()
                elif choice == "8":
                    self.delete_transaction()
                elif choice == "9":
                    if Confirm.ask("Вы уверены, что хотите выйти?"):
                        console.print("👋 До свидания!", style="bold blue")
                        break

                if choice != "9":
                    input("\n📱 Нажмите Enter для продолжения...")

            except KeyboardInterrupt:
                console.print("\n👋 До свидания!", style="bold blue")
                break
            except Exception as e:
                console.print(f"❌ Ошибка: {e}", style="red")
                input("📱 Нажмите Enter для продолжения...")

        # красиво закрываем БД
        try:
            self.cur.close()
            self.conn.close()
        except Exception:
            pass



if __name__ == "__main__":
    app = BudgetTracker()
    app.run()
