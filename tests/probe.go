package main
import("net";"encoding/binary";"io";"time";"fmt";"os";"crypto/rand")
func main(){
 c,e:=net.DialTimeout("tcp","127.0.0.1:1819",5*time.Second);if e!=nil{return};defer c.Close();c.SetDeadline(time.Now().Add(20*time.Second))
 c.Write([]byte{5,1,0}); b:=make([]byte,32768);io.ReadFull(c,b[:2]);c.Write([]byte{5,1,0,1,127,0,0,1,28,132});_,e=io.ReadFull(c,b[:10]);if e!=nil||b[1]!=0{fmt.Println("TEST gateway-unavailable");return};fmt.Println("TEST gateway-ready")
 for j,host:=range os.Args[1:]{
 a,_:=net.ResolveUDPAddr("udp",host);if a==nil{continue};ip:=a.IP.To4();f:=byte(2);if ip==nil{ip=a.IP.To16();f|=8}
 data:=make([]byte,20);data[1]=1;binary.BigEndian.PutUint32(data[4:],0x2112a442);rand.Read(data[8:]);if a.Port==123{data=make([]byte,48);data[0]=35}
 h:=append([]byte{0,0,f,byte(j),0},ip...);h=append(h,byte(a.Port>>8),byte(a.Port));h=append(h,data...);binary.LittleEndian.PutUint16(h,uint16(len(h)-2));c.Write(h)
 }
 seen:=map[byte]bool{};for{_,e=io.ReadFull(c,b[:2]);if e!=nil{break};n:=binary.LittleEndian.Uint16(b);if int(n)>len(b){break};_,e=io.ReadFull(c,b[:n]);if e!=nil{break};if !seen[b[1]]{fmt.Println("TEST reply-index",b[1],n);seen[b[1]]=true}}
}
