"""Pure-Python report calculations (no GUI, no database -> easy to unit-test)."""
from __future__ import annotations

from collections import defaultdict
from datetime import date


class ReportBuilder:
    def __init__(self, crops, harvests, expenses, tasks, inventory=None, events=None):
        self.crops = {c.id: c for c in crops}
        self.harvests = list(harvests)
        self.expenses = list(expenses)
        self.tasks = list(tasks)
        self.inventory = list(inventory or [])
        self.events = list(events or [])

    def total_revenue(self) -> float:
        return round(sum(h.revenue for h in self.harvests), 2)

    def total_expenses(self) -> float:
        return round(sum(e.amount for e in self.expenses), 2)

    def net_profit(self) -> float:
        return round(self.total_revenue() - self.total_expenses(), 2)

    def profit_margin(self) -> float:
        rev = self.total_revenue()
        if rev <= 0:
            return 0.0
        return round(self.net_profit() / rev * 100.0, 1)

    def total_production_kg(self) -> float:
        return round(sum(h.quantity_kg for h in self.harvests), 2)

    def yield_by_crop(self) -> dict[str, float]:
        totals: dict[str, float] = defaultdict(float)
        for h in self.harvests:
            crop = self.crops.get(h.crop_id)
            totals[crop.name if crop else "Unknown"] += h.quantity_kg
        return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))

    def revenue_by_crop(self) -> dict[str, float]:
        totals: dict[str, float] = defaultdict(float)
        for h in self.harvests:
            crop = self.crops.get(h.crop_id)
            totals[crop.name if crop else "Unknown"] += h.revenue
        return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))

    def expenses_by_category(self) -> dict[str, float]:
        totals: dict[str, float] = defaultdict(float)
        for e in self.expenses:
            totals[e.category] += e.amount
        return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))

    def task_counts(self) -> dict[str, int]:
        counts: dict[str, int] = defaultdict(int)
        for t in self.tasks:
            counts[t.status] += 1
        return dict(counts)

    def monthly_finance(self) -> list[tuple[str, float, float, float]]:
        """Return list of (month_label, income, expenses, profit) sorted chronologically."""
        inc: dict[tuple[int, int], float] = defaultdict(float)
        exp: dict[tuple[int, int], float] = defaultdict(float)
        for h in self.harvests:
            inc[(h.harvested_on.year, h.harvested_on.month)] += h.revenue
        for e in self.expenses:
            exp[(e.spent_on.year, e.spent_on.month)] += e.amount
        keys = sorted(set(inc) | set(exp))[-6:]
        multi_year = len({y for y, _ in keys}) > 1     # "Jan 25" vs "Jan 26" instead of two bare "Jan"s
        out = []
        for y, m in keys:
            label = date(y, m, 1).strftime("%b %y" if multi_year else "%b")
            i_val = round(inc[(y, m)], 2)
            e_val = round(exp[(y, m)], 2)
            out.append((label, i_val, e_val, round(i_val - e_val, 2)))
        return out

    def key_insights(self) -> list[tuple[str, str]]:
        """Auto-generated actionable farm insights based on live records."""
        insights: list[tuple[str, str]] = []
        rev = self.total_revenue()
        margin = self.profit_margin()
        if rev > 0:
            insights.append(("chart", f"Total harvest revenue reached ${rev:,.2f} with a {margin:.1f}% profit margin."))
        top_rev = list(self.revenue_by_crop().items())
        if top_rev:
            insights.append(("crop", f"{top_rev[0][0]} is your top-earning crop (${top_rev[0][1]:,.2f})."))
        top_yield = list(self.yield_by_crop().items())
        if top_yield:
            insights.append(("harvest", f"Highest harvest volume: {top_yield[0][0]} ({top_yield[0][1]:,.0f} kg)."))
        low_items = [i for i in self.inventory if i.is_low_stock()]
        if low_items:
            insights.append(("alert", f"{len(low_items)} inventory item(s) are at or below reorder level."))
        pending_tasks = sum(1 for t in self.tasks if t.status != "Done")
        if pending_tasks:
            insights.append(("task", f"{pending_tasks} task(s) are currently pending or scheduled."))
        if not insights:
            insights.append(("info", "Record harvests, expenses, and inventory to unlock automated insights."))
        return insights

    def as_text(self) -> str:
        lines = [
            "GREENGROW FARM REPORT",
            f"Generated: {date.today():%d %B %Y}",
            "",
            "FINANCIAL SUMMARY",
            f"  Total revenue : {self.total_revenue():>12,.2f}",
            f"  Total expenses: {self.total_expenses():>12,.2f}",
            f"  Net profit    : {self.net_profit():>12,.2f}",
            f"  Profit margin : {self.profit_margin():>11.1f}%",
            "",
            "YIELD BY CROP (kg)",
        ]
        lines += [f"  {n:<20}{v:>12,.1f}" for n, v in self.yield_by_crop().items()] or ["  No harvests recorded"]
        lines += ["", "EXPENSES BY CATEGORY"]
        lines += [f"  {n:<20}{v:>12,.2f}" for n, v in self.expenses_by_category().items()] or ["  No expenses recorded"]
        lines += ["", "TASKS"]
        lines += [f"  {n:<20}{v:>12}" for n, v in self.task_counts().items()] or ["  No tasks recorded"]
        if self.inventory:
            low = sum(1 for i in self.inventory if i.is_low_stock())
            total_val = sum(i.total_value for i in self.inventory)
            lines += [
                "",
                "INVENTORY SUMMARY",
                f"  Total items   : {len(self.inventory):>12}",
                f"  Total value   : {total_val:>12,.2f}",
                f"  Low stock     : {low:>12}",
            ]
        return "\n".join(lines)

    def as_document(self, meta=None):
        """The same farm report as a print-ready ExportDoc (used for the PDF / Word export)."""
        from .docexport import ExportDoc, Section
        money = lambda v: f"{v:,.2f}"                                   # noqa: E731
        secs = [Section("Financial summary", "facts", rows=[
            ["Total revenue", money(self.total_revenue())], ["Total expenses", money(self.total_expenses())],
            ["Net profit", money(self.net_profit())], ["Profit margin", f"{self.profit_margin():.1f}%"],
            ["Total production (kg)", f"{self.total_production_kg():,.1f}"]])]
        crops = self.yield_by_crop()
        rev = self.revenue_by_crop()
        secs.append(Section("Yield and revenue by crop", "table", ["Crop", "Yield (kg)", "Revenue"],
                            [[n, f"{v:,.1f}", money(rev.get(n, 0.0))] for n, v in crops.items()]))
        secs.append(Section("Expenses by category", "table", ["Category", "Amount"],
                            [[n, money(v)] for n, v in self.expenses_by_category().items()]))
        months = self.monthly_finance()
        if months:
            secs.append(Section("Monthly finance", "table", ["Month", "Income", "Expenses", "Profit"],
                                [[m, money(i), money(e), money(p)] for m, i, e, p in months]))
        secs.append(Section("Tasks", "table", ["Status", "Count"], [[n, str(v)] for n, v in self.task_counts().items()]))
        if self.inventory:
            low = sum(1 for i in self.inventory if i.is_low_stock())
            secs.append(Section("Inventory summary", "facts", rows=[
                ["Total items", str(len(self.inventory))],
                ["Total value", money(sum(i.total_value for i in self.inventory))], ["Low stock items", str(low)]]))
        secs.append(Section("Key insights", "text", paragraphs=[f"- {t}" for _, t in self.key_insights()]))
        return ExportDoc("GreenGrow Farm Report", f"Generated {date.today():%d %B %Y}", list(meta or []), secs)

    def as_detailed_document(self, meta=None, record_tables=(), currency: str = ""):
        """The Detailed Farm Report as a print-ready ExportDoc (PDF / Word / Excel).

        A management summary worked out from the live records, followed by the underlying database records.
        `record_tables` = [(heading, headers, rows), ...] holds those records as display text.
        `currency` is the symbol shown in column titles; amounts stay plain numbers so Excel can add them up.
        """
        from .docexport import ExportDoc, Section
        sym = f" ({currency.strip()})" if currency and currency.strip() else ""
        money = lambda v: f"{v:,.2f}"                                   # noqa: E731
        share = lambda part, whole: f"{(part / whole * 100.0) if whole else 0.0:.1f}%"   # noqa: E731

        counts = [[heading, str(len(rows))] for heading, _headers, rows in record_tables]
        secs = [Section("Report overview", "facts", rows=[
            ["Harvest records", str(len(self.harvests))], ["Expense records", str(len(self.expenses))],
            ["Task records", str(len(self.tasks))], ["Crops tracked", str(len(self.crops))],
            ["Inventory items", str(len(self.inventory))]])]
        revenue, expenses = self.total_revenue(), self.total_expenses()
        secs.append(Section("Financial summary", "facts", rows=[
            [f"Total revenue{sym}", money(revenue)], [f"Total expenses{sym}", money(expenses)],
            [f"Net profit{sym}", money(self.net_profit())], ["Profit margin", f"{self.profit_margin():.1f}%"],
            ["Total production (kg)", f"{self.total_production_kg():,.1f}"]]))

        yields, revs = self.yield_by_crop(), self.revenue_by_crop()
        secs.append(Section("Yield and revenue by crop", "table",
                            ["Crop", "Yield (kg)", f"Revenue{sym}", "Revenue share"],
                            [[n, f"{v:,.1f}", money(revs.get(n, 0.0)), share(revs.get(n, 0.0), revenue)]
                             for n, v in yields.items()]))
        secs.append(Section("Expenses by category", "table", ["Category", f"Amount{sym}", "Share of expenses"],
                            [[n, money(v), share(v, expenses)] for n, v in self.expenses_by_category().items()]))
        months = self.monthly_finance()
        if months:
            secs.append(Section("Monthly finance", "table",
                                ["Month", f"Income{sym}", f"Expenses{sym}", f"Profit{sym}"],
                                [[m, money(i), money(e), money(p)] for m, i, e, p in months]))
        secs.append(Section("Task status", "table", ["Status", "Count"],
                            [[n, str(v)] for n, v in self.task_counts().items()]))
        if self.inventory:
            low = sum(1 for i in self.inventory if i.is_low_stock())
            secs.append(Section("Inventory summary", "facts", rows=[
                ["Total items", str(len(self.inventory))],
                [f"Total stock value{sym}", money(sum(i.total_value for i in self.inventory))],
                ["Low stock items", str(low)]]))
        secs.append(Section("Key insights", "text", paragraphs=[f"- {t}" for _, t in self.key_insights()]))
        for heading, headers, rows in record_tables:                    # the actual database records
            secs.append(Section(heading, "table", list(headers), [list(r) for r in rows]))
        total = sum(int(n[1]) for n in counts)
        return ExportDoc("GreenGrow Detailed Farm Report",
                         f"Generated {date.today():%d %B %Y} - summary and {total} database record(s)",
                         list(meta or []), secs, polished_xlsx=True)
