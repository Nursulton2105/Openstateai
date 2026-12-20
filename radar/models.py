from django.db import models


class Contract(models.Model):
    """Davlat xaridi / shartnoma (data/ papkadagi CSV fayllardan)."""
    buyer = models.CharField("Buyurtmachi", max_length=400, db_index=True, blank=True)
    buyer_stir = models.CharField("Buyurtmachi STIR", max_length=20, db_index=True, blank=True)
    supplier = models.CharField("Yetkazib beruvchi", max_length=400, db_index=True, blank=True)
    supplier_stir = models.CharField("Yetkazib beruvchi STIR", max_length=20, db_index=True, blank=True)
    subject = models.CharField("Predmeti", max_length=600, blank=True)
    method = models.CharField("Xarid usuli", max_length=200, blank=True)
    contract_no = models.CharField("Shartnoma raqami", max_length=100, blank=True)
    date = models.DateField("Sana", null=True, blank=True, db_index=True)
    amount = models.DecimalField("Shartnoma qiymati", max_digits=20, decimal_places=2, default=0)
    start_amount = models.DecimalField("Boshlang'ich qiymat", max_digits=20, decimal_places=2, default=0)
    source_file = models.CharField("Manba fayl", max_length=200, blank=True)

    class Meta:
        verbose_name = "Shartnoma"
        verbose_name_plural = "Shartnomalar"
        ordering = ['-amount']

    def __str__(self):
        return f"{self.buyer[:40]} → {self.supplier[:40]} ({self.amount:,.0f})"


class BlacklistEntry(models.Model):
    """Insofsiz ijrochilar reestri."""
    name = models.CharField(max_length=400, blank=True)
    stir = models.CharField(max_length=20, blank=True, db_index=True)
    name_key = models.CharField(max_length=400, blank=True, db_index=True)
    reason = models.TextField(blank=True)
    date = models.CharField(max_length=50, blank=True)

    class Meta:
        verbose_name = "Insofsiz ijrochi"
        verbose_name_plural = "Insofsiz ijrochilar"


class OpennessEntry(models.Model):
    """Tashkilotlar ochiqlik indeksi."""
    name = models.CharField(max_length=400)
    name_key = models.CharField(max_length=400, db_index=True)
    stir = models.CharField(max_length=20, blank=True)
    score = models.FloatField(default=0)
    rank = models.IntegerField(default=0)

    class Meta:
        verbose_name = "Ochiqlik indeksi"
        verbose_name_plural = "Ochiqlik indeksi"
        ordering = ['rank', '-score']

    @property
    def category(self):
        return 'green' if self.score >= 71 else ('yellow' if self.score >= 55 else 'red')


class CivilDeal(models.Model):
    """Fuqaroviy bitimlar hisoboti (umumiy ko'rinishda saqlanadi)."""
    party_a = models.CharField(max_length=400, blank=True)
    party_b = models.CharField(max_length=400, blank=True)
    stir_a = models.CharField(max_length=20, blank=True, db_index=True)
    stir_b = models.CharField(max_length=20, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=20, decimal_places=2, default=0)
    date = models.DateField(null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "Fuqaroviy bitim"
        verbose_name_plural = "Fuqaroviy bitimlar"


class Signal(models.Model):
    """Radar signali — ochiq ma'lumotlardan aniqlangan shubhali holat."""
    KINDS = [
        ('blacklist', "Insofsiz ijrochi bilan shartnoma"),
        ('concentration', "Bitta yetkazib beruvchiga bog'lanib qolish"),
        ('splitting', "Shartnomani bo'laklash"),
        ('price_outlier', "Narx anomaliyasi"),
        ('no_discount', "Raqobatsiz (chegirmasiz) g'alaba"),
        ('low_openness', "Past ochiqlik + katta xaridlar"),
        ('round_amount', "Yumaloq summa"),
        ('civil_overlap', "Fuqaroviy bitim bilan kesishma"),
    ]
    SEVERITY = [('critical', 'Kritik'), ('high', 'Yuqori'), ('medium', "O'rta"), ('low', 'Past')]

    kind = models.CharField(max_length=30, choices=KINDS, db_index=True)
    severity = models.CharField(max_length=10, choices=SEVERITY, db_index=True)
    score = models.FloatField(default=0)
    title = models.CharField(max_length=300)
    detail = models.TextField(blank=True)
    buyer = models.CharField(max_length=400, blank=True, db_index=True)
    supplier = models.CharField(max_length=400, blank=True)
    supplier_stir = models.CharField(max_length=20, blank=True)
    amount = models.DecimalField(max_digits=20, decimal_places=2, default=0)
    contract = models.ForeignKey(Contract, null=True, blank=True, on_delete=models.SET_NULL, related_name='signals')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Signal"
        verbose_name_plural = "Signallar"
        ordering = ['-score', '-amount']


class ImportLog(models.Model):
    filename = models.CharField(max_length=200)
    role = models.CharField(max_length=30)
    rows = models.IntegerField(default=0)
    columns = models.JSONField(default=dict, blank=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class OrgProfile(models.Model):
    """Buyurtmachi (tashkilot) bo'yicha jamlama — scatter plot va reyting uchun."""
    name = models.CharField(max_length=400)
    name_key = models.CharField(max_length=400, db_index=True)
    stir = models.CharField(max_length=20, blank=True)
    contracts_count = models.IntegerField(default=0)
    suppliers_count = models.IntegerField(default=0)
    total_value = models.DecimalField(max_digits=22, decimal_places=2, default=0)
    top_supplier = models.CharField(max_length=400, blank=True)
    top_share = models.FloatField(default=0)
    openness_score = models.FloatField(null=True, blank=True)
    signals_count = models.IntegerField(default=0)
    risk_score = models.FloatField(default=0)

    class Meta:
        verbose_name = "Tashkilot profili"
        verbose_name_plural = "Tashkilot profillari"
        ordering = ['-risk_score', '-total_value']

    @property
    def risk_level(self):
        s = self.risk_score
        return 'critical' if s >= 75 else 'high' if s >= 50 else 'medium' if s >= 25 else 'low'

    @property
    def openness_category(self):
        if self.openness_score is None:
            return None
        return 'green' if self.openness_score >= 71 else ('yellow' if self.openness_score >= 55 else 'red')


class SupplierProfile(models.Model):
    """Yetkazib beruvchi bo'yicha jamlama."""
    name = models.CharField(max_length=400)
    name_key = models.CharField(max_length=400, db_index=True)
    stir = models.CharField(max_length=20, blank=True, db_index=True)
    contracts_count = models.IntegerField(default=0)
    buyers_count = models.IntegerField(default=0)
    total_value = models.DecimalField(max_digits=22, decimal_places=2, default=0)
    is_blacklisted = models.BooleanField(default=False)
    signals_count = models.IntegerField(default=0)
    risk_score = models.FloatField(default=0)

    class Meta:
        verbose_name = "Yetkazib beruvchi profili"
        verbose_name_plural = "Yetkazib beruvchi profillari"
        ordering = ['-risk_score', '-total_value']
