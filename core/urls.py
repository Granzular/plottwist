from django.urls import path
from django.views.generic import TemplateView

from . import accounts, ai_assistant_views, views, workspaces

app_name = 'core'

urlpatterns = [
    path('account/login/', accounts.sign_in, name='login'),
    path('account/register/', accounts.register, name='register'),
    path('account/logout/', accounts.sign_out, name='logout'),
    path('account/', accounts.profile, name='profile'),
    path('account/username/', accounts.change_username, name='change_username'),
    path('account/email/', accounts.change_email, name='change_email'),
    path('account/password/', accounts.change_password, name='change_password'),
    path('account/password/reset/', accounts.password_reset, name='password_reset'),
    path('account/delete/', accounts.delete_account, name='delete_account'),
    path('account/verify/<str:purpose>/', accounts.verify, name='verify_account_code'),
    path('account/verify/<str:purpose>/resend/', accounts.resend, name='resend_account_code'),
    path('workspace/', views.home, name='home'),
    path('labs/', TemplateView.as_view(template_name='core/labs/index.html'), name='labs'),
    path('labs/laboratory/', TemplateView.as_view(template_name='core/labs/workspace.html'), name='laboratory'),
    path('labs/sampling/', TemplateView.as_view(template_name='core/labs/sampling.html'), name='sampling'),
    path('labs/low-pass/', TemplateView.as_view(template_name='core/labs/lowpass.html'), name='lowpass'),
    path('workspaces/', workspaces.workspace_list, name='workspace_list'),
    path('workspaces/save/', workspaces.workspace_save, name='workspace_save'),
    path('workspaces/<int:workspace_id>/', workspaces.workspace_detail, name='workspace_detail'),
    path('workspaces/<int:workspace_id>/delete/', workspaces.workspace_delete, name='workspace_delete'),
    path('workspaces/<int:workspace_id>/assistant/', workspaces.workspace_assistant_conversation, name='workspace_assistant_conversation'),
    path('workspaces/<int:workspace_id>/assistant/turn/', ai_assistant_views.workspace_turn, name='workspace_assistant_turn'),
    path('assistant/history/', workspaces.assistant_conversation_history, name='assistant_conversation_history'),
    path('assistant/conversations/<int:conversation_id>/', workspaces.assistant_conversation_detail, name='assistant_conversation_detail'),
    path('workspaces/<int:workspace_id>/figures/<int:position>/', workspaces.workspace_figure, name='workspace_figure'),
    path(
        '',
        TemplateView.as_view(template_name='core/public/home.html'),
        name='public_home',
    ),
    path('guide/', views.user_guide, name='user_guide'),
    path(
        'about/',
        TemplateView.as_view(template_name='core/public/about.html'),
        name='about',
    ),
    path(
        'contact/',
        TemplateView.as_view(template_name='core/public/contact.html'),
        name='contact',
    ),
    path('privacy/', views.privacy_policy, name='privacy'),
    path(
        'terms/',
        TemplateView.as_view(template_name='core/public/terms.html'),
        name='terms',
    ),
    path('ai-assistant/generate/', ai_assistant_views.generate, name='ai_assistant_generate'),
    path('run/', views.run, name='run'),
    path('results/<uuid:execution_id>/figures/<int:index>/', views.figure, name='figure'),
    path('results/<uuid:execution_id>/figures/<int:index>/download/<str:format>/',
         views.download, {'kind': 'figure'}, name='download_figure'),
    path('results/<uuid:execution_id>/download/<str:format>/',
         views.download, {'kind': 'combined'}, name='download_figures'),
    path('results/<uuid:execution_id>/python/',
         views.download, {'kind': 'python', 'format': 'py'}, name='download_python'),
    path('results/<uuid:execution_id>/matlab/',
         views.download, {'kind': 'matlab', 'format': 'm'}, name='download_matlab'),
]
