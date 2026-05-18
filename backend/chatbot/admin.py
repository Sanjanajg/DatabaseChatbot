from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Chatbot, ChatSession, ChatMessage, BotAccess


admin.site.register(Chatbot)
admin.site.register(ChatSession)
admin.site.register(ChatMessage)
admin.site.register(BotAccess)