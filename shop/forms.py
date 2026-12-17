from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Review, ContactMessage, Order


class CustomerRegistrationForm(UserCreationForm):
    """Extended registration form with email and name fields."""
    first_name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'First Name',
        })
    )
    last_name = forms.CharField(
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Last Name',
        })
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Email Address',
        })
    )
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Username',
        })
    )
    password1 = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Password',
        })
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Confirm Password',
        })
    )

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'username', 'email', 'password1', 'password2')


class LoginForm(forms.Form):
    """Login form."""
    username = forms.CharField(
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Username',
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'class': 'form-control',
            'placeholder': 'Password',
        })
    )


class ReviewForm(forms.ModelForm):
    """Product review form."""
    class Meta:
        model = Review
        fields = ('rating', 'comment')
        widgets = {
            'rating': forms.Select(attrs={'class': 'form-select'}),
            'comment': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Write your review...',
            }),
        }


class ContactForm(forms.ModelForm):
    """Contact page form."""
    class Meta:
        model = ContactMessage
        fields = ('name', 'email', 'phone', 'subject', 'message')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Your Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Your Email'}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Phone Number (optional)'}),
            'subject': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Subject'}),
            'message': forms.Textarea(attrs={'class': 'form-control', 'rows': 5, 'placeholder': 'Your Message'}),
        }


class CheckoutForm(forms.ModelForm):
    """Checkout address and payment form."""
    class Meta:
        model = Order
        fields = ('full_name', 'email', 'phone', 'address', 'city', 'state', 'pincode', 'payment_method', 'notes')
        widgets = {
            'full_name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Full Name'}),
            'email': forms.EmailInput(attrs={'class': 'form-control', 'placeholder': 'Email Address'}),
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '10-digit mobile number',
                'maxlength': '10',
                'pattern': r'\d{10}',
                'inputmode': 'numeric',
            }),
            'address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Delivery Address'}),
            'city': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'District / City (auto-filled)'}),
            'state': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'State (auto-filled)'}),
            'pincode': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': '6-digit PIN Code',
                'maxlength': '6',
                'pattern': r'\d{6}',
                'inputmode': 'numeric',
            }),
            'payment_method': forms.Select(attrs={'class': 'form-select'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 2, 'placeholder': 'Order notes (optional)'}),
        }

    def clean_phone(self):
        raw = ''.join(ch for ch in (self.cleaned_data.get('phone') or '') if ch.isdigit())
        if raw.startswith('91') and len(raw) == 12:
            raw = raw[2:]
        if raw.startswith('0') and len(raw) == 11:
            raw = raw[1:]
        if len(raw) != 10:
            raise forms.ValidationError('Please enter a valid 10-digit mobile number.')
        return f'+91{raw}'

    def clean_pincode(self):
        raw = ''.join(ch for ch in (self.cleaned_data.get('pincode') or '') if ch.isdigit())
        if len(raw) != 6:
            raise forms.ValidationError('Please enter a valid 6-digit PIN code.')
        return raw


class NewsletterForm(forms.Form):
    """Newsletter subscription form."""
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter your email address',
        })
    )
