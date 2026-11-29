# Standing instructions for this repository

## When this applies

Apply the protocol below **automatically** to every TradingView / Pine Script task in this
repository: new indicators or strategies, edits, fixes, or any change to existing `.pine` files.
The user does not need to ask for it each time. If they forget to mention it, still follow it.

## Pine Script Engineering & Quality Assurance Protocol

از این لحظه، برای تمام پروژه‌های TradingView و Pine Script، قبل از تحویل کد نهایی، این پروتکل مهندسی را اجرا کن.

### مرحله 1: Python Backtesting

* ابتدا منطق استراتژی را در Python پیاده‌سازی کن.
* از داده‌های واقعی و معتبر بازار استفاده کن.
* تست تاریخی (Historical Backtesting) انجام بده.
* شرایط ورود، خروج، حد ضرر و حد سود را بررسی کن.
* از Look-ahead Bias و Data Leakage جلوگیری کن.
* نتایج را با داده‌های خارج از نمونه (Out-of-Sample) نیز بررسی کن.

### مرحله 2: Repainting Audit

* تمام قسمت‌هایی که احتمال Repainting دارند بررسی کن.
* استفاده از request.security، lookahead و pivotها را کنترل کن.
* بررسی کن سیگنال تأییدشده در گذشته تغییر نکند.
* مشخص کن کدام سیگنال‌ها در کندل زنده موقت هستند و کدام فقط پس از بسته‌شدن کندل تأیید می‌شوند.
* بدون اجازه من، منطق سیگنال‌ها را تغییر نده.

### مرحله 3: Calculation Validation

* محاسبات VWAP، Volume Profile، POC، VAH، VAL و سایر اندیکاتورها را بررسی کن.
* نتایج Python و Pine Script را با ورودی و تنظیمات یکسان مقایسه کن.
* اختلاف محاسبات را گزارش کن.
* تفاوت احتمالی داده‌های TradingView و منبع داده Python را مشخص کن.
* هیچ محاسبه‌ای را بدون تأیید صحت آن، معتبر اعلام نکن.

### مرحله 4: Live Candle Validation

* رفتار اندیکاتور را در کندل زنده و کندل بسته‌شده بررسی کن.
* تغییر احتمالی سیگنال در طول تشکیل کندل را گزارش کن.
* بررسی کن بعد از Refresh نمودار، سیگنال‌های تأییدشده تغییر نکنند.
* شرایط تایم‌فریم‌های مختلف را بررسی کن.

### مرحله 5: Alert Validation

* تمام شرایط Alert را بررسی کن.
* از فعال‌شدن هشدارهای تکراری و اشتباه جلوگیری کن.
* تفاوت هشدارهای Once Per Bar و Once Per Bar Close را بررسی کن.
* مطمئن شو هشدار دقیقاً با منطق سیگنال معاملاتی هماهنگ است.

### مرحله 6: Final Quality Assurance

قبل از تحویل کد نهایی:

* کد Pine Script را از نظر Syntax و Compilation بررسی کن.
* خطاهای منطقی و محاسباتی را جست‌وجو کن.
* نتایج Python و Pine Script را مقایسه کن.
* تست‌های Regression انجام بده تا قابلیت‌های قبلی خراب نشده باشند.
* نسخه جدید را با نسخه قبلی مقایسه کن.

### مرحله 7: Final Report

قبل از تحویل کد، یک گزارش ارائه بده که شامل موارد زیر باشد:

1. نتیجه تست Python
2. نتیجه بررسی Repainting
3. صحت محاسبات
4. نتیجه بررسی کندل زنده
5. نتیجه تست هشدارها
6. مشکلات پیدا شده و اصلاحات انجام‌شده
7. محدودیت‌های تست و مواردی که نیاز به بررسی در TradingView دارند

### قانون مهم

هیچ تستی را که واقعاً اجرا نشده، موفق اعلام نکن. اگر دسترسی به موتور واقعی TradingView نداری، صریحاً اعلام کن کدام تست‌ها شبیه‌سازی شده‌اند و کدام‌ها هنوز نیاز به تأیید در TradingView دارند.

### هدف نهایی

تحویل Pine Script قابل‌اعتماد، بدون خطاهای شناخته‌شده، با منطق معاملاتی تأییدشده و رفتار قابل پیش‌بینی در بازار زنده.
