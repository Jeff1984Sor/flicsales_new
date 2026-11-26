/**
 * Tipos do Chat interno (Comercial › Chat interno, rotas `/comercial/chat/*`).
 * Formato combinado em docs/contrato-parte3.md, seção 6.
 */

export type TipoConversa = "direta" | "grupo";

export type TipoRegistroChat = "oportunidade" | "empresa" | "pessoa" | "proposta" | "atividade";

export const TIPOS_REGISTRO_CHAT: { valor: TipoRegistroChat; rotulo: string }[] = [
  { valor: "oportunidade", rotulo: "Oportunidade" },
  { valor: "empresa", rotulo: "Empresa" },
  { valor: "pessoa", rotulo: "Pessoa" },
  { valor: "proposta", rotulo: "Proposta" },
  { valor: "atividade", rotulo: "Atividade" },
];

export const rotuloRegistroChat = (t: string) => TIPOS_REGISTRO_CHAT.find((x) => x.valor === t)?.rotulo ?? t;

export interface ParticipanteChat {
  id: number;
  nome: string;
}

export interface UltimaMensagemChat {
  texto: string;
  autor_nome: string | null;
  criado_em: string;
}

export interface ConversaChat {
  id: number;
  tipo: TipoConversa;
  /** direta: nome do outro usuário */
  nome: string | null;
  equipe_id: number | null;
  participantes: ParticipanteChat[];
  ultima_mensagem: UltimaMensagemChat | null;
  nao_lidas: number;
}

export interface RegistroChat {
  tipo: TipoRegistroChat;
  id: number;
  rotulo: string;
  href: string | null;
}

export interface MensagemChat {
  id: number;
  autor_id: number;
  autor_nome: string | null;
  texto: string;
  criado_em: string;
  registro: RegistroChat | null;
}

export type NovaConversa =
  | { tipo: "direta"; usuario_id: number }
  | { tipo: "grupo"; nome: string; participantes_ids: number[]; equipe_id: number | null };

export interface NovaMensagem {
  texto: string;
  registro_tipo: TipoRegistroChat | null;
  registro_id: number | null;
}

export interface NaoLidasChat {
  total: number;
}

export interface EquipeOpcao {
  id: number;
  nome: string;
}

/** Registro escolhido em "Vincular registro" (antes de enviar). */
export interface RegistroEscolhido {
  tipo: TipoRegistroChat;
  id: number;
  rotulo: string;
}
