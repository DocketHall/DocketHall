// Pass connections on: node forward.mjs <listen address> <port> <target address> <port>
import net from 'node:net';

const [host, port, toHost, toPort] = process.argv.slice(2);
net.createServer((from) => {
  const to = net.connect(Number(toPort), toHost);
  from.pipe(to).pipe(from);
  for (const [end, other] of [[from, to], [to, from]]) end.on('error', () => other.destroy());
}).listen(Number(port), host);
