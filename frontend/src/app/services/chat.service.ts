import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';
import { Source } from '../models/chat.model';

const API = 'http://127.0.0.1:8000';

interface AskResponse {
  answer: string;
  sources: { docId: number; name: string; page: number }[];
}

@Injectable({ providedIn: 'root' })
export class ChatService {
  private http = inject(HttpClient);

  ask(question: string): Observable<{ text: string; sources: Source[] }> {
    return this.http.post<AskResponse>(`${API}/ask`, { question }).pipe(

        map((res) => ({
        text: res.answer,
        sources: res.sources.map((s) => ({ documentName: s.name, page: s.page })),
      })),
    );
  }
}