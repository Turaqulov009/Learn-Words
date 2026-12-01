from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('health/', views.health, name='health'),
    path('signup/', views.signup, name='signup'),
    path('settings/', views.settings_view, name='settings'),

    path('words/', views.word_list, name='word_list'),
    path('words/add/', views.word_add, name='word_add'),
    path('words/<int:pk>/edit/', views.word_edit, name='word_edit'),
    path('words/<int:pk>/delete/', views.word_delete, name='word_delete'),
    path('words/<int:pk>/toggle-learned/', views.word_toggle_learned, name='word_toggle_learned'),
    path('words/<int:pk>/toggle-difficult/', views.word_toggle_difficult, name='word_toggle_difficult'),

    path('progress/', views.progress, name='progress'),

    path('practice/', views.practice_home, name='practice_home'),
    path('practice/results/<int:pk>/', views.practice_results, name='practice_results'),

    path('practice/flashcards/', views.practice_flashcards, name='practice_flashcards'),
    path('practice/flashcards/result/', views.practice_flashcards_result, name='practice_flashcards_result'),

    path('practice/multiple-choice/', views.practice_multiple_choice, name='practice_multiple_choice'),
    path(
        'practice/multiple-choice/result/',
        views.practice_multiple_choice_result,
        name='practice_multiple_choice_result',
    ),

    path('practice/word-order/', views.practice_word_order, name='practice_word_order'),
    path('practice/word-order/result/', views.practice_word_order_result, name='practice_word_order_result'),

    path('practice/matching/', views.practice_matching, name='practice_matching'),
    path('practice/matching/result/', views.practice_matching_result, name='practice_matching_result'),

    path('practice/listening/', views.practice_listening, name='practice_listening'),
    path('practice/listening/result/', views.practice_listening_result, name='practice_listening_result'),

    path('practice/fill-blanks/', views.practice_fill_blanks, name='practice_fill_blanks'),
    path('practice/fill-blanks/result/', views.practice_fill_blanks_result, name='practice_fill_blanks_result'),

    path('tutor/', views.virtual_tutor, name='virtual_tutor'),
    path('tutor/answer/', views.virtual_tutor_answer, name='virtual_tutor_answer'),
]
