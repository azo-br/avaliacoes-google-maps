"""Incorpora exportações Yext ao index.html e recalcula a jornada do cliente (NLP)."""
import argparse
import csv
import hashlib
import json
import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path

START = date(2026, 8, 30)
DATA = re.compile(r'(<script id="dashboard-data" type="application/json">)(.*?)(</script>)', re.S)
UFS = dict(zip(
    'Acre|Alagoas|Amapá|Amazonas|Bahia|Ceará|Distrito Federal|Espírito Santo|Goiás|Maranhão|Mato Grosso|Mato Grosso do Sul|Minas Gerais|Pará|Paraíba|Paraná|Pernambuco|Piauí|Rio de Janeiro|Rio Grande do Norte|Rio Grande do Sul|Rondônia|Roraima|Santa Catarina|São Paulo|Sergipe|Tocantins'.split('|'),
    'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(),
))

JOURNEY_RULES = [
    ("Necessidade do veículo", [
        ("Pane ou problema relatado", re.compile(
            r'\b('
            r'pane|emergencia|quebrou|quebrado|quebrada|falhando|falha no|falha do|queimad[oa]|queimou|'
            r'parou de funcionar|carro parou|bateria parou|nao liga|nao pegava|nao pega|nao deu partida|'
            r'descarregou|descarregada|sem bateria|acabou a bateria|no prego|na estrada|na pista|'
            r'urgencia|urgente|socorro|imprevisto|apuro|perrengue|salv(ou|aram|ar)|'
            r'problema no carro|problema com meu carro|problema no veiculo|problema com o carro|'
            r'defeito no carro|defeito no veiculo|vazando|vazamento|superaquec'
            r')\b'
        )),
        ("Busca por peça ou solução específica", re.compile(
            r'\b('
            r'precisava de|precisando de|procurando|fui buscar|fui atras|atras de um|atras de uma|'
            r'busquei|procurar um|procurar uma|vim comprar|fui comprar|fui na loja comprar|'
            r'nao encontrei a peca|nao encontrei o produto|nao tinha a peca|nao tinham a peca|'
            r'item simples|peca especifica|pecas especificas'
            r')\b'
        )),
    ]),
    ("Contato, WhatsApp, Orçamentos", [
        ("Estoque e variedade", re.compile(
            r'\b('
            r'estoque|variedade|variedades|varias opcoes|muitas opcoes|opcoes de|so tem uma opcao|'
            r'tem de tudo|tem tudo|tudo que precis|tudo o que precis|completa|completo|'
            r'em falta|faltou|falta de peca|falta de produto|nao tinha|nao tinham|sem estoque|'
            r'indisponivel|disponibilidade|diversidade|gama de|encontrei tudo|encontrei o que|'
            r'achei tudo|achei o que|pouca variedade|poucas opcoes|loja limitada|catalogo|'
            r'ampla variedade|grande variedade|muito completa|super completa'
            r')\b'
        )),
        ("Telefone, WhatsApp e canais digitais", re.compile(
            r'\b('
            r'telefone|telefones|liguei|ligar|ligacao|ligacoes|nao atende|ninguem atende|nunca atende|'
            r'desliga na|desligou na|whatsapp|whats|wpp|zap|site|aplicativo|app|online|'
            r'canal digital|canais digitais|internet|chat|instagram|mensagem|mensagens|'
            r'numero para contato|numero de contato|televendas|sac|contato telefonico'
            r')\b'
        )),
        ("Consulta e orçamento", re.compile(
            r'\b('
            r'orcamento|orcamentos|cotacao|cotar|consultar|consulta de|pedi preco|pedir preco|'
            r'saber o preco|verificar disponibilidade|ver se tinha|confirmar se tinha|'
            r'pesquisa de preco|pesquisar preco|informacao por telefone'
            r')\b'
        )),
    ]),
    ("Atendimento e acesso à loja", [
        ("Atendimento e postura da equipe", re.compile(
            r'\b('
            r'atendimento|atendimeto|antendimento|atendiemnto|atendid[oa]s?|atender|atendem|'
            r'atendente|atendentes|vendedor|vendedora|vendedores|vendedoras|'
            r'colaborador|colaboradora|colaboradores|funcionario|funcionaria|funcionara|funcionarios|funcionarias|'
            r'gerente|subgerente|sub gerente|supervisor|supervisora|equipe|time|pessoal|'
            r'atencios[oa]s?|prestativ[oa]s?|educad[oa]s?|mal educad[oa]s?|maleducad[oa]s?|'
            r'simpatic[oa]s?|simpatia|cordial|cordialidade|gentil|gentileza|proativ[oa]|proatividade|'
            r'grosso|grossa|grossos|rude|rudes|arrogante|arrogantes|deboche|ma vontade|'
            r'ignorou|ignoraram|descaso|despreparo|despreparad[oa]s?|falta de respeito|'
            r'recepcao|recebido|recebida|acolhimento|profissional|profissionais|profissionalismo|'
            r'tratamento|trataram|postura|paciencia|solicit[oa]s?|competencia|competente|'
            r'prioritario|prioridade|mal atendid|ninguem me atendeu|ninguem veio|'
            r'excelente|otimo|otima|maravilhos[oa]|sensacional|impecavel|nota 10|nota mil|nota 1000|'
            r'parabens|obrigad[oa]|agradec|pessimo|pessima|horrivel|deixou a desejar'
            r')\b'
        )),
        ("Espera, fila e agilidade", re.compile(
            r'\b('
            r'fila|filas|espera|esperar|esperando|demora|demorado|demorada|demorou|demoram|'
            r'lento|lenta|lentidao|agil|agilidade|rapido|rapida|rapidez|prontamente|na hora|'
            r'minutos|tempao|muito tempo|desisti|fui embora|sem atendimento|prioritario|prioridade|'
            r'fazer hora|larga.*esperando'
            r')\b'
        )),
        ("Acesso, horários e estrutura", re.compile(
            r'\b('
            r'estacionamento|horario|horarios|aberto|aberta|fechou|fechada|fechado|'
            r'domingo|feriado|sabado|noite|24 horas|localizacao|bem localizada|facil acesso|'
            r'ambiente|limpa|limpo|limpeza|organizada|organizado|organizacao|estrutura|espaco|'
            r'ar condicionado|climatizada|loja bonita|loja limpa|loja organizada|banheiro'
            r')\b'
        )),
    ]),
    ("Orientação e diagnóstico", [
        ("Orientação e compatibilidade", re.compile(
            r'\b('
            r'orientacao|orientou|orientaram|explicacao|explicou|explicaram|duvida|duvidas|'
            r'tirou.*duvida|sanou|esclareceu|esclarecendo|indicou|indicacao|recomendou|'
            r'compatibilidade|compativel|peca certa|peca errada|pecas erradas|modelo certo|modelo errado|'
            r'bateria certa|bateria ideal|melhor opcao|conhecimento|tecnico|especialista|'
            r'ajudou a escolher|ajudou a encontrar|soube informar|nao sabia|nao sabe|ensinou|ensonou|'
            r'direcionamento|auxiliou|auxilio|suporte tecnico|tira duvidas'
            r')\b'
        )),
        ("Teste, inspeção e diagnóstico", re.compile(
            r'\b('
            r'scanner|scaner|escaner|checkup|check up|check-up|diagnostico|'
            r'teste|testou|testaram|testar|inspecao|avaliou|verificou|verificar o problema|'
            r'medir|mediu|alternador|carga da bateria|revisar as conexoes|leitura de.*defeitos|'
            r'passar o aparelho|aparelho de teste|multimetro|voltimetro'
            r')\b'
        )),
    ]),
    ("Compra e execução", [
        ("Preços e custo-benefício", re.compile(
            r'\b('
            r'preco|precos|valor|valores|caro|cara|caros|barato|barata|acessivel|acessiveis|'
            r'preco justo|precos justos|custo beneficio|custo-beneficio|promocao|desconto|descontos|'
            r'oferta|ofertas|em conta|salgado|abusivo|tabelado|melhorou o valor|melhorar o valor'
            r')\b'
        )),
        ("Pagamento e caixa", re.compile(
            r'\b('
            r'caixa|caixas|pagamento|pagar|paguei|parcela|parcelamento|sem juros|plano de pagamento|'
            r'cartao|maquininha|maquina de cartao|maquina parou|pix|dinheiro|nota fiscal|cupom|'
            r'sacola|sacolas|sacolinha|sacolinhas|cobram.*sacol|cobrar.*sacol|cobranca|troco|boleto|credito|debito'
            r')\b'
        )),
        ("Instalação e troca de componentes", re.compile(
            r'\b('
            r'instalacao|instalou|instalar|instalam|instalando|instalaram|'
            r'troca da bateria|troca de bateria|trocar a bateria|trocou a bateria|trocar minha bateria|trocaram a bateria|'
            r'troca de lampada|troca da lampada|trocar a lampada|trocou a lampada|trocar os farois|trocou os farois|'
            r'troca de palheta|troca da palheta|trocar a palheta|trocou a palheta|trocou o limpador|troca do limpador|trocou o braco|'
            r'troca de oleo|troca do oleo|trocar o oleo|trocou o oleo|troca gratis|troca gratuita|instalacao gratuita|'
            r'substituicao|substituiu|montagem|montou|colocou a bateria|colocou a lampada|colocou a palheta|realizaram a troca|realizou a troca|fez a troca'
            r')\b'
        )),
        ("Qualidade dos produtos", re.compile(
            r'\b('
            r'qualidade|original|originais|genuina|genuinas|primeira linha|grandes marcas|boas marcas|'
            r'excelente produto|otimo produto|otimos produtos|bons produtos|produtos bons|produtos excelentes|'
            r'pecas de qualidade|pecas boas|defeito de fabrica|produto ruim|baixa qualidade|falsificad|produto de otima'
            r')\b'
        )),
    ]),
    ("Pós-venda e fidelização", [
        ("Garantia, devolução e troca de produto", re.compile(
            r'\b('
            r'garantia|devolucao|devolver|estorno|reembolso|reembolsar|'
            r'troca de produto|trocar o produto|trocar a peca|troca da peca|'
            r'nao quiseram trocar|nao trocaram|recusaram a troca|pos venda|pos-venda|procon'
            r')\b'
        )),
        ("Retorno e recomendação", re.compile(
            r'\b('
            r'recomendo|recomendamos|super recomendo|indico|super indico|indicarei|nao indicarei|'
            r'voltarei|volto|voltar|nao volto|nunca mais|nao pretendo retornar|nao retornarei|evitarei voltar|'
            r'virei cliente|virei fa|cliente fiel|sempre compro|sempre vou|sempre fui|como sempre|'
            r'fidelidade|concorrente ganhou'
            r')\b'
        )),
    ]),
]

def normalize_text(value):
    text = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'\s+', ' ', text).strip()

def classify_week_reviews(rows):
    total = len(rows)
    text_count = 0
    classified = 0
    stage_stats = [[[0, 0], [[0, 0] for _ in topics]] for _, topics in JOURNEY_RULES]
    for row in rows:
        comment = (row[4] or '').strip()
        if not comment:
            continue
        text_count += 1
        normalized = normalize_text(comment)
        is_low = 1 if row[2] <= 2 else 0
        any_hit = False
        for si, (_, topics) in enumerate(JOURNEY_RULES):
            stage_hit = False
            for ti, (_, pattern) in enumerate(topics):
                if pattern.search(normalized):
                    stage_hit = True
                    any_hit = True
                    stage_stats[si][1][ti][0] += 1
                    stage_stats[si][1][ti][1] += is_low
            if stage_hit:
                stage_stats[si][0][0] += 1
                stage_stats[si][0][1] += is_low
        if any_hit:
            classified += 1
    return {
        'total': total,
        'text': text_count,
        'classified': classified,
        'stages': [{'base': base, 'topics': topics} for base, topics in stage_stats],
    }

def build_journey_analytics(all_periods):
    stages_meta = [{'name': name, 'topics': [t for t, _ in topics]} for name, topics in JOURNEY_RULES]
    by_period = {}
    for p_key in sorted(all_periods.keys(), key=int):
        weeks = all_periods[p_key]
        if any(weeks):
            by_period[p_key] = [classify_week_reviews(week_rows) for week_rows in weeks]
    latest_p = max(by_period.keys(), key=int) if by_period else '4'
    return {
        'stages': stages_meta,
        'byPeriod': by_period,
        'weekly': by_period.get(latest_p, []),
    }

def review_date(value):
    value = value.strip()
    if re.match(r'^\d{4}-\d{2}-\d{2}', value):
        return date.fromisoformat(value[:10])
    return datetime.strptime(value.split()[0], '%d/%m/%Y').date()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='*', type=Path)
    parser.add_argument('--html', type=Path, default=Path(__file__).with_name('index.html'))
    parser.add_argument('--rebuild-journey', action='store_true', help='Recalcula apenas journeyAnalytics a partir da base já no HTML')
    args = parser.parse_args()
    if not args.csv and not args.rebuild_journey:
        parser.error('Informe pelo menos um arquivo CSV ou use --rebuild-journey')
    html = args.html.read_text(encoding='utf-8')
    match = DATA.search(html)
    data = json.loads(match[2])
    periods = data.setdefault('fiscalReviews', {})
    periods['4'] = data['reviews']
    stores = data['stores']
    store_index = {label.rsplit('(', 1)[-1].rstrip(')'): i for i, label in enumerate(stores)}
    seen = {tuple(row[:5]) for weeks in periods.values() for week in weeks for row in week}
    known_ids = {row[5]: row for weeks in periods.values() for week in weeks for row in week if len(row) > 5}
    added = Counter()
    duplicates = outside = 0
    for source in args.csv:
        with source.open(encoding='utf-8-sig', newline='') as file:
            reader = csv.DictReader(file)
            required = {'Created Date', 'Entity ID', 'Rating', 'City', 'State', 'Review', 'Author Name'}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError(f'{source.name}: colunas Yext ausentes: {required - set(reader.fieldnames or [])}')
            for row in reader:
                day = review_date(row['Created Date'])
                offset = (day - START).days
                if not 0 <= offset < 364:
                    outside += 1
                    continue
                p, w = divmod(offset // 7, 4)
                entity = row['Entity ID'].strip()
                score = float(row['Rating'])
                if not entity or score not in range(1, 6):
                    raise ValueError(f'{source.name}, linha {reader.line_num}: loja ou nota inválida')
                if entity not in store_index:
                    store_index[entity] = len(stores)
                    state = row['State'].strip()
                    stores.append(f"{row['City'].strip()}/{UFS.get(state, state)} ({entity})")
                review = [day.isoformat(), store_index[entity], int(score), row['Author Name'].strip(), row['Review'].strip()]
                identity = (row.get('ID') or row.get('External ID') or '').strip()
                if identity:
                    identity = hashlib.sha256(identity.encode()).hexdigest()
                if tuple(review) in seen or identity and identity in known_ids:
                    duplicates += 1
                    continue
                seen.add(tuple(review))
                if identity:
                    # Store only the digest in the published HTML.
                    review.append(identity)
                    known_ids[identity] = review
                periods.setdefault(str(p + 1), [[], [], [], []])[w].append(review)
                added[p + 1, w + 1] += 1
    for weeks in periods.values():
        for rows in weeks:
            rows.sort(key=lambda row: row[0], reverse=True)
    data['journeyAnalytics'] = build_journey_analytics(periods)
    data['reviews'] = periods.pop('4')
    payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', r'\u003c')
    output = args.html.with_suffix('.html.tmp')
    output.write_text(html[:match.start(2)] + payload + html[match.end(2):], encoding='utf-8')
    output.replace(args.html)
    for (p, w), count in sorted(added.items()):
        print(f'P{p} Semana {w}: {count} novas')
    if args.csv:
        print(f'{duplicates} já presentes, {outside} fora do FY2027')
    p_summary = ', '.join(
        f"P{p} ({sum(w['total'] for w in weeks)} aval., {sum(w['classified'] for w in weeks)} classif.)"
        for p, weeks in sorted(data['journeyAnalytics']['byPeriod'].items(), key=lambda kv: int(kv[0]))
    )
    print(f'Jornada recalculada: {p_summary}')

if __name__ == '__main__':
    main()
