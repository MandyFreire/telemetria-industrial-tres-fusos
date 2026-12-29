// Pré-processamento JavaScript do Zabbix. Recebe a resposta do modbus.get com dois registradores uint16,
// na ordem em que o CLP de São Paulo grava: palavra baixa primeiro. Monta o float IEEE 754 de 32 bits.
// É a mesma "desinversão de palavras" que o gateway faz, feita de forma independente.
var r = JSON.parse(value);
var bits = r[1] * 65536 + r[0];
var sinal = bits >= 2147483648 ? -1 : 1;
var expoente = Math.floor(bits / 8388608) % 256;
var fracao = bits % 8388608;
if (expoente === 0) return sinal * fracao * Math.pow(2, -149);
if (expoente === 255) return fracao ? NaN : sinal * Infinity;
return sinal * (1 + fracao / 8388608) * Math.pow(2, expoente - 127);
