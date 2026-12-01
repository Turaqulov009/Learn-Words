from datetime import timedelta

from django.db.models import Count, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import PracticeAnswer, PracticeSession, UserProfile, Word, WordProgress


def get_or_create_profile(user):
    try:
        profile, _ = UserProfile.objects.get_or_create(user=user)
        return profile
    except Exception:
        # Safe fallback object if migrations are not applied yet.
        return UserProfile(user=user, daily_goal=10, current_streak=0, longest_streak=0)


def update_streak(user):
    profile = get_or_create_profile(user)
    today = timezone.localdate()
    if profile.last_practice_date == today:
        return profile
    if profile.last_practice_date == today - timedelta(days=1):
        profile.current_streak += 1
    else:
        profile.current_streak = 1
    profile.longest_streak = max(profile.longest_streak, profile.current_streak)
    profile.last_practice_date = today
    profile.save(update_fields=['current_streak', 'longest_streak', 'last_practice_date'])
    return profile


def practiced_today_count(user, day=None):
    day = day or timezone.localdate()
    try:
        return PracticeAnswer.objects.filter(session__user=user, created_at__date=day).count()
    except Exception:
        return 0


def user_stats(user):
    try:
        total = Word.objects.filter(user=user).count()
    except Exception:
        total = 0

    learned = difficult = learning = 0
    session_count = accuracy = points = 0
    try:
        progress_qs = WordProgress.objects.filter(user=user, word__user=user)
        learned = progress_qs.filter(is_learned=True).count()
        difficult = progress_qs.filter(is_difficult=True).count()
        learning = max(total - learned, 0)

        sessions = PracticeSession.objects.filter(user=user)
        session_count = sessions.count()
        totals = sessions.aggregate(score=Sum('score'), asked=Sum('total'), points=Sum('points'))
        asked = totals['asked'] or 0
        score = totals['score'] or 0
        points = totals['points'] or 0
        accuracy = int(round((score / asked) * 100)) if asked else 0
    except Exception:
        learning = max(total - learned, 0)

    profile = get_or_create_profile(user)
    today = timezone.localdate()
    practiced_today = practiced_today_count(user, today)
    goal = getattr(profile, 'daily_goal', None) or 10
    goal_percent = min(100, int(round((practiced_today / goal) * 100))) if goal else 0

    try:
        if profile.last_practice_date and profile.last_practice_date < today - timedelta(days=1):
            if profile.current_streak:
                profile.current_streak = 0
                profile.save(update_fields=['current_streak'])
    except Exception:
        pass

    return {
        'total_words': total,
        'learned_words': learned,
        'learning_words': learning,
        'difficult_words': difficult,
        'progress_percent': int(round((learned / total) * 100)) if total else 0,
        'session_count': session_count,
        'accuracy': accuracy,
        'points': points,
        'streak': getattr(profile, 'current_streak', 0) or 0,
        'longest_streak': getattr(profile, 'longest_streak', 0) or 0,
        'daily_goal': goal,
        'practiced_today': practiced_today,
        'goal_percent': goal_percent,
    }


def weekly_activity(user, days=7):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (
        PracticeSession.objects.filter(user=user, created_at__date__gte=start)
        .annotate(day=TruncDate('created_at'))
        .values('day')
        .annotate(count=Count('id'), correct=Sum('score'), asked=Sum('total'))
        .order_by('day')
    )
    by_day = {r['day']: r for r in rows}
    labels = []
    counts = []
    accuracy = []
    for i in range(days):
        day = start + timedelta(days=i)
        labels.append(day.strftime('%a'))
        row = by_day.get(day)
        counts.append(row['count'] if row else 0)
        if row and row['asked']:
            accuracy.append(int(round((row['correct'] / row['asked']) * 100)))
        else:
            accuracy.append(0)
    return {'labels': labels, 'counts': counts, 'accuracy': accuracy}


def recent_words(user, limit=6):
    words = list(Word.objects.filter(user=user).select_related('category')[:limit])
    return attach_progress(user, words)


def attach_progress(user, words):
    progress_map = {
        p.word_id: p
        for p in WordProgress.objects.filter(user=user, word_id__in=[w.id for w in words])
    }
    for word in words:
        prog = progress_map.get(word.id)
        word.is_learned = bool(prog and prog.is_learned)
        word.is_difficult = bool(prog and prog.is_difficult)
        word.progress_obj = prog
    return words
