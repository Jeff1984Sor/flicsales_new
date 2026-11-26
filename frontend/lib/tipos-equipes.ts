// Equipes (Configurações › Equipes) — GET/POST/PATCH /api/config/equipes e /config/equipes/opcoes.

export interface MembroEquipe {
  id: number;
  nome: string;
  email: string | null;
}

export interface Equipe {
  id: number;
  nome: string;
  descricao: string | null;
  lider_id: number | null;
  lider_nome: string | null;
  ativo: boolean;
  membros: MembroEquipe[];
  total_membros: number;
}

/** Corpo de criar/alterar equipe (nada se exclui: inativar com ativo=false). */
export interface EquipeIn {
  nome?: string;
  descricao?: string | null;
  lider_id?: number | null;
  ativo?: boolean;
  membros_ids?: number[];
}

export interface EquipeOpcao {
  id: number;
  nome: string;
}
