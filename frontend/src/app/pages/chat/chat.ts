import { Component, ElementRef, signal, inject, viewChild } from '@angular/core';
import { ChatMessage, Source } from '../../models/chat.model';
import { HttpErrorResponse } from '@angular/common/http';
import { ChatService } from '../../services/chat.service';


@Component({
  selector: 'app-chat',
  imports: [],
  templateUrl: './chat.html',
  styleUrl: './chat.css',
})
export class Chat {
  private chatService = inject(ChatService);

  messages = signal<ChatMessage[]>([
    {
      id: 1,
      role: 'assistant',
      text: 'Hi! Ask me anything about your uploaded documents.',
    },
  ]);

  draft = signal('');
  isTyping = signal(false);

  chatBox = viewChild<ElementRef<HTMLElement>>('chatBox');

  private nextId = 2;

  onInput(event: Event) {
    this.draft.set((event.target as HTMLInputElement).value);
  }

  send() {
    const text = this.draft().trim();
    if (!text || this.isTyping()) return;

    this.messages.update((list) => [
      ...list,
      { id: this.nextId++, role: 'user', text },
    ]);
    this.draft.set('');
    this.isTyping.set(true);
    this.scrollToBottom();

    this.chatService.ask(text).subscribe({
      next: (answer) => this.addAssistantMessage(answer.text, answer.sources),
      error: (err: HttpErrorResponse) => {
        const detail = 
        err.status === 0
        ? 'Could not reach the server. Is the backend running?'
        : (err.error?.detail ?? 'Something went wrong. Please try again.');
        this.addAssistantMessage(`⚠️ ${detail}`);
      },
    })
  }

  private addAssistantMessage(text: string, sources?: Source[]){
     this.messages.update((list) => [
      ...list,
      { id: this.nextId++, role: 'assistant', text, sources },
    ]);
    this.isTyping.set(false);
    this.scrollToBottom();
  }

  
  private scrollToBottom() {
    setTimeout(() => {
      const el = this.chatBox()?.nativeElement;
      if (el) el.scrollTop = el.scrollHeight;
    });
  }
}