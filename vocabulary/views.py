import json
import logging
import random
import re

from django.contrib import messages
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db import connection, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import AppPasswordChangeForm, SettingsForm, SignUpForm, WordForm
from .models import Category, PracticeAnswer, PracticeSession, Word, WordProgress
from .services import (
    attach_progress,
    get_or_create_profile,
    recent_words,
    update_streak,
    user_stats,
    weekly_activity,
)

logger = logging.getLogger(__name__)


@require_GET
def health(request):
    """Lightweight production diagnostics (no secrets)."""
    payload = {'ok': False}
    try:
        connection.ensure_connection()
        payload['database'] = 'ok'
    except Exception as exc:
        payload['database'] = f'{type(exc).__name__}: {exc}'
        return JsonResponse(payload, status=500)

    try:
        tables = set(connection.introspection.table_names())
    except Exception as exc:
        payload['tables_error'] = f'{type(exc).__name__}: {exc}'
        tables = set()

    payload['tables'] = {
        'auth_user': 'auth_user' in tables,
        'vocabulary_userprofile': 'vocabulary_userprofile' in tables,
        'vocabulary_word': 'vocabulary_word' in tables,
        'vocabulary_wordprogress': 'vocabulary_wordprogress' in tables,
        'vocabulary_practicesession': 'vocabulary_practicesession' in tables,
        'vocabulary_practiceanswer': 'vocabulary_practiceanswer' in tables,
    }

    try:
        from django.db.migrations.recorder import MigrationRecorder

        applied = list(
            MigrationRecorder.Migration.objects.filter(app='vocabulary')
            .values_list('name', flat=True)
        )
        payload['vocabulary_migrations'] = applied
    except Exception as exc:
        payload['vocabulary_migrations'] = f'{type(exc).__name__}: {exc}'

    User = get_user_model()
    try:
        with transaction.atomic():
            User.objects.create_user(
                username='__healthcheck_tmp__',
                password='HealthCheck123!',
            )
            transaction.set_rollback(True)
        payload['create_user'] = 'ok'
    except Exception as exc:
        payload['create_user'] = f'{type(exc).__name__}: {exc}'

    payload['ok'] = (
        payload.get('database') == 'ok'
        and payload['tables'].get('auth_user')
        and payload.get('create_user') == 'ok'
    )
    return JsonResponse(payload)


def signup(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
            except Exception:
                logger.exception('signup: form.save failed')
                messages.error(request, 'Could not create account. Please try again.')
                return render(request, 'registration/signup.html', {'form': form})
            try:
                get_or_create_profile(user)
            except Exception:
                logger.exception('signup: profile create failed for user %s', user.pk)
            try:
                login(request, user)
            except Exception:
                logger.exception('signup: login failed for user %s', user.pk)
                messages.success(request, 'Account created. Please log in.')
                return redirect('login')
            messages.success(request, 'Welcome to WordNest! Your account is ready.')
            return redirect('home')
    else:
        form = SignUpForm()
    return render(request, 'registration/signup.html', {'form': form})


@login_required
def home(request):
    stats = user_stats(request.user)
    week = weekly_activity(request.user)
    recent = recent_words(request.user, 6)
    return render(
        request,
        'vocabulary/home.html',
        {
            'stats': stats,
            'week_json': json.dumps(week),
            'recent_words': recent,
            'active_nav': 'dashboard',
        },
    )


@login_required
def word_list(request):
    q = request.GET.get('q', '').strip()
    category_id = request.GET.get('category', '').strip()
    status = request.GET.get('status', '').strip()

    words = list(
        Word.objects.filter(user=request.user).select_related('category')
    )
    attach_progress(request.user, words)

    if q:
        ql = q.lower()
        words = [
            w for w in words
            if ql in w.english.lower()
            or ql in w.translation.lower()
            or ql in (w.example or '').lower()
        ]
    if category_id.isdigit():
        words = [w for w in words if w.category_id == int(category_id)]
    if status == 'learned':
        words = [w for w in words if w.is_learned]
    elif status == 'learning':
        words = [w for w in words if not w.is_learned]
    elif status == 'difficult':
        words = [w for w in words if w.is_difficult]

    categories = Category.objects.filter(user=request.user)
    return render(
        request,
        'vocabulary/word_list.html',
        {
            'words': words,
            'q': q,
            'category_id': category_id,
            'status': status,
            'categories': categories,
            'active_nav': 'vocabulary',
        },
    )


@login_required
def word_add(request):
    if request.method == 'POST':
        form = WordForm(request.POST, user=request.user)
        if form.is_valid():
            word = form.save(commit=False)
            word.user = request.user
            word.save()
            WordProgress.objects.get_or_create(user=request.user, word=word)
            messages.success(request, f'“{word.english}” was added to your vocabulary.')
            return redirect('word_list')
    else:
        form = WordForm(user=request.user)
    return render(
        request,
        'vocabulary/word_form.html',
        {'form': form, 'title': 'Add New Word', 'active_nav': 'add_word'},
    )


@login_required
def word_edit(request, pk):
    word = get_object_or_404(Word, pk=pk, user=request.user)
    if request.method == 'POST':
        form = WordForm(request.POST, instance=word, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Word updated successfully.')
            return redirect('word_list')
    else:
        form = WordForm(instance=word, user=request.user)
    return render(
        request,
        'vocabulary/word_form.html',
        {'form': form, 'title': 'Edit Word', 'word': word, 'active_nav': 'vocabulary'},
    )


@login_required
@require_POST
def word_delete(request, pk):
    word = get_object_or_404(Word, pk=pk, user=request.user)
    label = word.english
    word.delete()
    messages.success(request, f'“{label}” was deleted.')
    return redirect('word_list')


@login_required
@require_POST
def word_toggle_learned(request, pk):
    word = get_object_or_404(Word, pk=pk, user=request.user)
    progress, _ = WordProgress.objects.get_or_create(user=request.user, word=word)
    progress.is_learned = not progress.is_learned
    if progress.is_learned:
        progress.is_difficult = False
    progress.save(update_fields=['is_learned', 'is_difficult'])
    state = 'learned' if progress.is_learned else 'learning'
    messages.success(request, f'“{word.english}” marked as {state}.')
    return redirect(request.META.get('HTTP_REFERER') or 'word_list')


@login_required
@require_POST
def word_toggle_difficult(request, pk):
    word = get_object_or_404(Word, pk=pk, user=request.user)
    progress, _ = WordProgress.objects.get_or_create(user=request.user, word=word)
    progress.is_difficult = not progress.is_difficult
    progress.save(update_fields=['is_difficult'])
    state = 'difficult' if progress.is_difficult else 'normal'
    messages.success(request, f'“{word.english}” marked as {state}.')
    return redirect(request.META.get('HTTP_REFERER') or 'word_list')


@login_required
def progress(request):
    stats = user_stats(request.user)
    week = weekly_activity(request.user)
    recent = PracticeSession.objects.filter(user=request.user)[:12]
    difficult = attach_progress(
        request.user,
        list(
            Word.objects.filter(
                user=request.user,
                progress__user=request.user,
                progress__is_difficult=True,
            ).select_related('category')[:8]
        ),
    )
    achievements = []
    if stats['total_words'] >= 5:
        achievements.append({'title': 'Collector', 'desc': 'Added 5+ words'})
    if stats['learned_words'] >= 3:
        achievements.append({'title': 'Quick Learner', 'desc': 'Learned 3+ words'})
    if stats['streak'] >= 3:
        achievements.append({'title': 'On Fire', 'desc': f'{stats["streak"]}-day streak'})
    if stats['session_count'] >= 5:
        achievements.append({'title': 'Practice Pro', 'desc': 'Completed 5+ sessions'})
    if stats['accuracy'] >= 80 and stats['session_count'] >= 3:
        achievements.append({'title': 'Sharp Mind', 'desc': '80%+ accuracy'})

    return render(
        request,
        'vocabulary/progress.html',
        {
            'stats': stats,
            'week_json': json.dumps(week),
            'recent': recent,
            'difficult': difficult,
            'achievements': achievements,
            'active_nav': 'progress',
        },
    )


@login_required
def settings_view(request):
    profile = get_or_create_profile(request.user)
    settings_form = SettingsForm(instance=profile, user=request.user)
    password_form = AppPasswordChangeForm(user=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'profile':
            settings_form = SettingsForm(request.POST, instance=profile, user=request.user)
            if settings_form.is_valid():
                settings_form.save()
                messages.success(request, 'Settings saved.')
                return redirect('settings')
        elif action == 'password':
            password_form = AppPasswordChangeForm(user=request.user, data=request.POST)
            if password_form.is_valid():
                user = password_form.save()
                update_session_auth_hash(request, user)
                messages.success(request, 'Password updated.')
                return redirect('settings')

    return render(
        request,
        'vocabulary/settings.html',
        {
            'settings_form': settings_form,
            'password_form': password_form,
            'active_nav': 'settings',
        },
    )


@login_required
def practice_home(request):
    stats = user_stats(request.user)
    with_examples = Word.objects.filter(user=request.user).exclude(example='').count()
    return render(
        request,
        'vocabulary/practice_home.html',
        {
            'stats': stats,
            'with_examples': with_examples,
            'active_nav': 'practice',
        },
    )


def _get_user_words(user):
    return list(Word.objects.filter(user=user).select_related('category'))


def _words_with_examples(user):
    words = []
    for w in _get_user_words(user):
        if w.example and w.english.lower() in w.example.lower():
            words.append(w)
    return words


def _ensure_progress(user, word):
    progress, _ = WordProgress.objects.get_or_create(user=user, word=word)
    return progress


def _mark_attempt(user, word, correct):
    progress = _ensure_progress(user, word)
    progress.last_practiced = timezone.now()
    progress.register_attempt(correct)


def _finalize_session(user, practice_type, answers_payload, duration_seconds=0):
    """
    answers_payload: list of dicts with keys: id, correct (bool), answer (str)
    """
    word_ids = [a.get('id') for a in answers_payload]
    words = {w.id: w for w in Word.objects.filter(user=user, id__in=word_ids)}
    score = 0
    answer_rows = []

    for item in answers_payload:
        word = words.get(item.get('id'))
        if not word:
            continue
        correct = bool(item.get('correct'))
        if correct:
            score += 1
        _mark_attempt(user, word, correct)
        answer_rows.append((word, correct, (item.get('answer') or '')[:500]))

    total = len(answer_rows)
    points = score * 10
    session = PracticeSession.objects.create(
        user=user,
        practice_type=practice_type,
        score=score,
        total=total,
        points=points,
        duration_seconds=max(0, int(duration_seconds or 0)),
    )
    PracticeAnswer.objects.bulk_create(
        [
            PracticeAnswer(session=session, word=word, is_correct=correct, user_answer=ans)
            for word, correct, ans in answer_rows
        ]
    )
    update_streak(user)
    return session


def _parse_json_body(request):
    try:
        return json.loads(request.body.decode('utf-8'))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None


@login_required
def practice_results(request, pk):
    session = get_object_or_404(PracticeSession, pk=pk, user=request.user)
    answers = session.answers.select_related('word')
    need_practice = [a.word for a in answers if not a.is_correct]
    return render(
        request,
        'vocabulary/practice_results.html',
        {
            'session': session,
            'answers': answers,
            'need_practice': need_practice,
            'incorrect': session.total - session.score,
            'active_nav': 'practice',
        },
    )


@login_required
def practice_flashcards(request):
    words = _get_user_words(request.user)
    if len(words) < 1:
        messages.info(request, 'Add at least one word to practice flashcards.')
        return redirect('word_add')
    payload = [
        {
            'id': w.id,
            'english': w.english,
            'translation': w.translation,
            'example': w.example,
            'pronunciation': w.pronunciation,
        }
        for w in words
    ]
    random.shuffle(payload)
    return render(
        request,
        'vocabulary/practice_flashcards.html',
        {'words_json': json.dumps(payload), 'active_nav': 'practice'},
    )


@login_required
@require_POST
def practice_flashcards_result(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'ok': False}, status=400)

    answers = []
    for wid in data.get('known_ids', []):
        answers.append({'id': wid, 'correct': True, 'answer': 'known'})
    for wid in data.get('review_ids', []):
        answers.append({'id': wid, 'correct': False, 'answer': 'need_practice'})

    session = _finalize_session(
        request.user,
        PracticeSession.FLASHCARDS,
        answers,
        data.get('duration_seconds', 0),
    )
    return JsonResponse({'ok': True, 'redirect': f'/practice/results/{session.id}/'})


@login_required
def practice_multiple_choice(request):
    words = _get_user_words(request.user)
    if len(words) < 2:
        messages.info(request, 'Add at least 2 words for multiple choice practice.')
        return redirect('word_add')

    questions = []
    sample = words[:]
    random.shuffle(sample)
    sample = sample[: min(10, len(sample))]

    for word in sample:
        others = [w for w in words if w.id != word.id]
        options = [word.translation] + [w.translation for w in random.sample(others, min(3, len(others)))]
        while len(options) < 4:
            options.append(random.choice(words).translation)
        options = list(dict.fromkeys(options))[:4]
        random.shuffle(options)
        questions.append(
            {
                'id': word.id,
                'prompt': word.english,
                'pronunciation': word.pronunciation,
                'options': options,
                'answer': word.translation,
            }
        )

    return render(
        request,
        'vocabulary/practice_multiple_choice.html',
        {'questions_json': json.dumps(questions), 'active_nav': 'practice'},
    )


@login_required
@require_POST
def practice_multiple_choice_result(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'ok': False}, status=400)

    raw = data.get('answers', [])
    word_ids = [a.get('id') for a in raw]
    words = {w.id: w for w in Word.objects.filter(user=request.user, id__in=word_ids)}
    answers = []
    for item in raw:
        word = words.get(item.get('id'))
        if not word:
            continue
        selected = (item.get('selected') or '').strip()
        correct = selected.lower() == word.translation.strip().lower()
        answers.append({'id': word.id, 'correct': correct, 'answer': selected})

    session = _finalize_session(
        request.user,
        PracticeSession.MULTIPLE_CHOICE,
        answers,
        data.get('duration_seconds', 0),
    )
    return JsonResponse({'ok': True, 'redirect': f'/practice/results/{session.id}/'})


@login_required
def practice_word_order(request):
    words = _words_with_examples(request.user)
    if len(words) < 1:
        messages.info(
            request,
            'Word Order needs example sentences. Add examples that include the English word.',
        )
        return redirect('word_add')

    sample = words[:]
    random.shuffle(sample)
    sample = sample[: min(8, len(sample))]
    questions = []
    for w in sample:
        parts = w.example.split()
        if len(parts) < 3:
            continue
        shuffled = parts[:]
        random.shuffle(shuffled)
        # Ensure shuffled differs when possible
        if shuffled == parts and len(parts) > 1:
            shuffled[0], shuffled[-1] = shuffled[-1], shuffled[0]
        questions.append(
            {
                'id': w.id,
                'answer': parts,
                'shuffled': shuffled,
                'translation': w.translation,
                'english': w.english,
            }
        )

    if not questions:
        messages.info(request, 'Need longer example sentences (3+ words) for Word Order.')
        return redirect('word_add')

    return render(
        request,
        'vocabulary/practice_word_order.html',
        {'questions_json': json.dumps(questions), 'active_nav': 'practice'},
    )


@login_required
@require_POST
def practice_word_order_result(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'ok': False}, status=400)

    raw = data.get('answers', [])
    word_ids = [a.get('id') for a in raw]
    words = {w.id: w for w in Word.objects.filter(user=request.user, id__in=word_ids)}
    answers = []
    for item in raw:
        word = words.get(item.get('id'))
        if not word:
            continue
        user_order = item.get('order') or []
        correct_parts = word.example.split()
        correct = user_order == correct_parts
        answers.append({'id': word.id, 'correct': correct, 'answer': ' '.join(user_order)})

    session = _finalize_session(
        request.user,
        PracticeSession.WORD_ORDER,
        answers,
        data.get('duration_seconds', 0),
    )
    return JsonResponse({'ok': True, 'redirect': f'/practice/results/{session.id}/'})


@login_required
def practice_matching(request):
    words = _get_user_words(request.user)
    if len(words) < 2:
        messages.info(request, 'Add at least 2 words for the matching game.')
        return redirect('word_add')

    sample = random.sample(words, min(6, len(words)))
    left = [{'id': w.id, 'text': w.english} for w in sample]
    right = [{'id': w.id, 'text': w.translation} for w in sample]
    random.shuffle(left)
    random.shuffle(right)
    return render(
        request,
        'vocabulary/practice_matching.html',
        {
            'left_json': json.dumps(left),
            'right_json': json.dumps(right),
            'active_nav': 'practice',
        },
    )


@login_required
@require_POST
def practice_matching_result(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'ok': False}, status=400)

    pairs = data.get('pairs', [])
    answers = []
    for pair in pairs:
        correct = pair.get('left_id') == pair.get('right_id')
        answers.append(
            {
                'id': pair.get('id') or pair.get('left_id'),
                'correct': correct,
                'answer': pair.get('match') or '',
            }
        )

    # Include failed attempts recorded by client
    for fail in data.get('failed', []):
        answers.append(
            {
                'id': fail.get('id'),
                'correct': False,
                'answer': fail.get('match') or 'mismatch',
            }
        )

    session = _finalize_session(
        request.user,
        PracticeSession.MATCHING,
        answers,
        data.get('duration_seconds', 0),
    )
    return JsonResponse({'ok': True, 'redirect': f'/practice/results/{session.id}/'})


@login_required
def practice_listening(request):
    words = _get_user_words(request.user)
    if len(words) < 2:
        messages.info(request, 'Add at least 2 words for listening practice.')
        return redirect('word_add')

    sample = words[:]
    random.shuffle(sample)
    sample = sample[: min(10, len(sample))]
    questions = []
    for w in sample:
        others = [x for x in words if x.id != w.id]
        options = [w.english] + [x.english for x in random.sample(others, min(3, len(others)))]
        while len(options) < 4:
            options.append(random.choice(words).english)
        options = list(dict.fromkeys(options))[:4]
        random.shuffle(options)
        questions.append(
            {
                'id': w.id,
                'english': w.english,
                'translation': w.translation,
                'options': options,
            }
        )

    return render(
        request,
        'vocabulary/practice_listening.html',
        {'questions_json': json.dumps(questions), 'active_nav': 'practice'},
    )


@login_required
@require_POST
def practice_listening_result(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'ok': False}, status=400)

    raw = data.get('answers', [])
    word_ids = [a.get('id') for a in raw]
    words = {w.id: w for w in Word.objects.filter(user=request.user, id__in=word_ids)}
    answers = []
    for item in raw:
        word = words.get(item.get('id'))
        if not word:
            continue
        selected = (item.get('selected') or '').strip()
        correct = selected.lower() == word.english.strip().lower()
        answers.append({'id': word.id, 'correct': correct, 'answer': selected})

    session = _finalize_session(
        request.user,
        PracticeSession.LISTENING,
        answers,
        data.get('duration_seconds', 0),
    )
    return JsonResponse({'ok': True, 'redirect': f'/practice/results/{session.id}/'})


@login_required
def practice_fill_blanks(request):
    words = _words_with_examples(request.user)
    if len(words) < 1:
        messages.info(
            request,
            'Fill in the Blanks needs example sentences that include the English word.',
        )
        return redirect('word_add')

    sample = words[:]
    random.shuffle(sample)
    sample = sample[: min(8, len(sample))]
    questions = []
    for w in sample:
        pattern = re.compile(re.escape(w.english), re.IGNORECASE)
        blanked = pattern.sub('______', w.example, count=1)
        questions.append(
            {
                'id': w.id,
                'sentence': blanked,
                'answer': w.english,
                'translation': w.translation,
            }
        )

    return render(
        request,
        'vocabulary/practice_fill_blanks.html',
        {'questions_json': json.dumps(questions), 'active_nav': 'practice'},
    )


@login_required
@require_POST
def practice_fill_blanks_result(request):
    data = _parse_json_body(request)
    if data is None:
        return JsonResponse({'ok': False}, status=400)

    raw = data.get('answers', [])
    word_ids = [a.get('id') for a in raw]
    words = {w.id: w for w in Word.objects.filter(user=request.user, id__in=word_ids)}
    answers = []
    for item in raw:
        word = words.get(item.get('id'))
        if not word:
            continue
        typed = (item.get('typed') or '').strip()
        correct = typed.lower() == word.english.strip().lower()
        answers.append({'id': word.id, 'correct': correct, 'answer': typed})

    session = _finalize_session(
        request.user,
        PracticeSession.FILL_BLANKS,
        answers,
        data.get('duration_seconds', 0),
    )
    return JsonResponse({'ok': True, 'redirect': f'/practice/results/{session.id}/'})


# --- Virtual Tutor (rule-based, uses only saved vocabulary) ---

def _tutor_build_question(word, all_words):
    others = [w for w in all_words if w.id != word.id]
    options = [word.translation]
    if others:
        options += [w.translation for w in random.sample(others, min(3, len(others)))]
    while len(options) < 4:
        options.append(word.translation)
    options = list(dict.fromkeys(options))[:4]
    random.shuffle(options)
    prompts = [
        f'What is the Uzbek meaning of “{word.english}”?',
        f'Choose the correct translation for “{word.english}”.',
        f'Which option matches “{word.english}”?',
    ]
    return {
        'word_id': word.id,
        'english': word.english,
        'translation': word.translation,
        'example': word.example,
        'pronunciation': word.pronunciation,
        'prompt': random.choice(prompts),
        'options': options,
        'answer': word.translation,
    }


@login_required
def virtual_tutor(request):
    words = _get_user_words(request.user)
    if len(words) < 2:
        messages.info(request, 'Add at least 2 words so your tutor can quiz you.')
        return redirect('word_add')

    wants_start = request.GET.get('start') == '1'
    in_progress = 'tutor_queue' in request.session

    if not in_progress and not wants_start:
        return render(
            request,
            'vocabulary/virtual_tutor.html',
            {
                'started': False,
                'word_count': len(words),
                'active_nav': 'tutor',
            },
        )

    if wants_start or not in_progress:
        queue = words[:]
        random.shuffle(queue)
        queue = queue[: min(8, len(queue))]
        request.session['tutor_queue'] = [w.id for w in queue]
        request.session['tutor_index'] = 0
        request.session['tutor_score'] = 0
        request.session['tutor_total'] = 0
        request.session['tutor_answers'] = []
        request.session['tutor_started'] = timezone.now().isoformat()
        request.session.pop('tutor_feedback', None)

    if request.GET.get('continue') == '1' and request.session.get('tutor_feedback'):
        request.session.pop('tutor_feedback', None)
        request.session['tutor_index'] = request.session.get('tutor_index', 0) + 1

    queue_ids = request.session.get('tutor_queue', [])
    index = request.session.get('tutor_index', 0)
    feedback = request.session.get('tutor_feedback')

    if queue_ids and index >= len(queue_ids):
        answers_meta = request.session.pop('tutor_answers', [])
        duration = 0
        started = request.session.pop('tutor_started', None)
        if started:
            try:
                started_dt = timezone.datetime.fromisoformat(started)
                if timezone.is_naive(started_dt):
                    started_dt = timezone.make_aware(started_dt, timezone.get_current_timezone())
                duration = int((timezone.now() - started_dt).total_seconds())
            except Exception:
                duration = 0
        session = _finalize_session(
            request.user,
            PracticeSession.VIRTUAL_TUTOR,
            answers_meta,
            duration,
        )
        for key in (
            'tutor_queue', 'tutor_index', 'tutor_score', 'tutor_total',
            'tutor_current_answer', 'tutor_current_word', 'tutor_feedback',
        ):
            request.session.pop(key, None)
        return redirect('practice_results', pk=session.id)

    word = get_object_or_404(Word, pk=queue_ids[index], user=request.user)
    question = _tutor_build_question(word, words)
    request.session['tutor_current_answer'] = question['answer']
    request.session['tutor_current_word'] = word.id

    return render(
        request,
        'vocabulary/virtual_tutor.html',
        {
            'question': question,
            'index': index + 1,
            'total': len(queue_ids),
            'score': request.session.get('tutor_score', 0),
            'feedback': feedback,
            'active_nav': 'tutor',
            'started': True,
        },
    )


@login_required
@require_POST
def virtual_tutor_answer(request):
    selected = (request.POST.get('selected') or '').strip()
    word_id = request.session.get('tutor_current_word')
    expected = request.session.get('tutor_current_answer') or ''
    word = get_object_or_404(Word, pk=word_id, user=request.user)
    correct = selected.lower() == expected.strip().lower()

    request.session['tutor_total'] = request.session.get('tutor_total', 0) + 1
    if correct:
        request.session['tutor_score'] = request.session.get('tutor_score', 0) + 1
        feedback = {
            'ok': True,
            'text': f'Correct! “{word.english}” means “{word.translation}”.',
        }
    else:
        feedback = {
            'ok': False,
            'text': f'Not quite. “{word.english}” means “{word.translation}”.',
        }

    answers = request.session.get('tutor_answers', [])
    answers.append({'id': word.id, 'correct': correct, 'answer': selected})
    request.session['tutor_answers'] = answers
    request.session['tutor_feedback'] = feedback
    return redirect('virtual_tutor')
