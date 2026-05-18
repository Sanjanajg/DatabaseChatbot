from django.db import models
from django.contrib.auth.models import User
from .utils.security import encrypt, decrypt

def get_default_superuser():
    user = User.objects.filter(is_superuser=True).first()
    return user.id if user else None

class Chatbot(models.Model):
    name = models.CharField(max_length=100)

    server = models.CharField(max_length=200)
    database_name = models.CharField(max_length=200)

    username = models.CharField(max_length=200, blank=True, null=True)
    password = models.CharField(max_length=200, blank=True, null=True)

    def set_password(self, raw_password):
        self.password = encrypt(raw_password)

    def get_password(self):
        return decrypt(self.password) if self.password else None

    created_at = models.DateTimeField(auto_now_add=True)
      
    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        default=get_default_superuser  # 🔥 THIS LINE
    )

    def __str__(self):
        return self.name


# ✅ NEW: Chat Sessions (like ChatGPT conversations)
from django.contrib.auth.models import User

class ChatSession(models.Model):
    chatbot = models.ForeignKey(Chatbot, on_delete=models.CASCADE)
    user = models.ForeignKey(User, on_delete=models.CASCADE)  # 🔥 ADD THIS
    title = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.chatbot.name} - {self.title}"


# ✅ NEW: Individual Messages inside a session
class ChatMessage(models.Model):
    ROLE_CHOICES = [
        ("user", "User"),
        ("bot", "Bot"),
    ]

    session = models.ForeignKey(
        ChatSession,
        on_delete=models.CASCADE,
        related_name="messages"
    )

    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    is_error = models.BooleanField(default=False)

    # ✅ NEW FIELDS
    sql_query = models.TextField(blank=True, null=True)
    results = models.JSONField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)



class BotAccess(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    bot = models.ForeignKey(Chatbot, on_delete=models.CASCADE)

    class Meta:
        unique_together = ("user", "bot")

    def __str__(self):
        return f"{self.user.username} → {self.bot.name}"