<template>
  <NavBar />
  <main class="recovery">
    <template v-if="enrollment">
      <h1>证书恢复</h1>
      <p>证书遗失或过期后，在此提交申请。请向管理员提供申请编号，核验身份后当面领取有效期十分钟的领取码。</p>
      <el-card v-if="mine">
        <h3>申请 #{{ mine.id }} · {{ labels[mine.state] }}</h3>
        <p>{{ mine.reason }}</p><p v-if="mine.note">处理说明：{{ mine.note }}</p>
        <template v-if="mine.state === 'approved' || mine.retry">
          <el-input v-model="code" placeholder="领取码" />
          <el-input v-model="password" type="password" show-password placeholder="证书导入密码（至少 8 位；重试下载使用首次设置的密码）" />
          <el-button :loading="busy" :disabled="!code || password.length < 8" @click="run(claim)">领取 .p12</el-button>
        </template>
      </el-card>
      <form v-if="ready && !['pending','approved'].includes(mine?.state || '')" @submit.prevent="run(apply)">
        <el-input v-model="reason" maxlength="256" placeholder="请说明遗失或过期情况" />
        <el-button native-type="submit" type="primary" :loading="busy" :disabled="!reason.trim()">提交恢复申请</el-button>
      </form>
    </template>
    <template v-else>
      <h1>证书管理台</h1>
      <el-radio-group v-model="tab" @change="resetPage"><el-radio-button value="queue">申请与处理记录</el-radio-button><el-radio-button value="users">用户目录</el-radio-button></el-radio-group>
      <template v-if="tab === 'queue'">
        <el-alert v-if="issuedCode" :title="'请当面交给已核验的申请人：' + issuedCode" type="success" @close="issuedCode = ''" />
        <el-card v-for="r in rows" :key="r.id">
          <h3>#{{ r.id }} · {{ r.username }} · {{ labels[r.state] }}</h3><p>{{ r.reason }}</p>
          <small>申请时间 {{ r.createdAt }} UTC</small>
          <p v-if="r.note">管理员 #{{ r.reviewer }} · {{ r.note }} · {{ r.reviewedAt }} UTC</p>
          <p v-if="r.claimedAt">已领取 · {{ r.claimedAt }} UTC</p>
          <template v-if="r.state === 'pending'">
            <el-input v-model="notes[r.id]" maxlength="256" placeholder="填写独立核验方式与处理意见" />
            <el-button :disabled="busy || !notes[r.id]?.trim()" @click="run(() => decide(r.id,true))">核验通过，挂失并批准</el-button>
            <el-button :disabled="busy || !notes[r.id]?.trim()" @click="run(() => decide(r.id,false))">驳回</el-button>
          </template>
        </el-card>
        <p v-if="ready && !rows.length">暂无申请记录</p>
      </template>
      <template v-else>
        <form @submit.prevent="resetPage"><el-input v-model="query" placeholder="按用户名查找" /><el-button native-type="submit">查询</el-button></form>
        <el-table :data="users"><el-table-column prop="username" label="用户名"/><el-table-column prop="role" label="角色"/><el-table-column prop="certificateStatus" label="证书状态"/></el-table>
      </template>
      <el-button :disabled="page === 1" @click="page--; refresh()">上一页</el-button>
      <el-button :disabled="(tab === 'queue' ? rows : users).length < 50" @click="page++; refresh()">下一页</el-button>
    </template>
  </main>
</template>
<script setup lang="ts">
import { onMounted, onUnmounted, ref, reactive } from 'vue';
import { ElMessage } from 'element-plus';
import NavBar from '../components/NavBar.vue';
import api from '../api/request';
import { enrollment } from '../access';
import { downloadBlob } from '../utils/download';
type Ticket = {id:number; username?:string; reason:string; state:string; note:string; reviewer:number; createdAt:string; reviewedAt:string; claimedAt:string; retry:boolean};
const mine=ref<Ticket|null>(null), rows=ref<Ticket[]>([]), users=ref<{username:string;role:string;certificateStatus:string}[]>([]);
const reason=ref(''), password=ref(''), code=ref(''), issuedCode=ref(''), query=ref('');
const notes=reactive<Record<number,string>>({}), tab=ref('queue'), page=ref(1), ready=ref(false), busy=ref(false);
const labels:Record<string,string>={pending:'待核验',approved:'可领取',claimed:'已领取',expired:'领取码已过期',rejected:'已驳回'};
let timer:number;
async function refresh(){
  if(enrollment) mine.value=await api.get('/api/recovery/mine');
  else if(tab.value==='queue') rows.value=await api.get('/api/recovery/queue',{params:{page:page.value}});
  else users.value=await api.get('/api/recovery/users',{params:{page:page.value,username:query.value}});
  ready.value=true;
}
function resetPage(){page.value=1; void refresh();}
async function run(action:()=>Promise<void>){if(busy.value)return; busy.value=true;try{await action();await refresh();}finally{busy.value=false;}}
async function apply(){await api.post('/api/recovery/apply',{reason:reason.value});reason.value='';}
async function claim(){
  const blob=await api.post<Blob>('/api/recovery/claim/'+mine.value!.id,{password:password.value,code:code.value.trim()},{responseType:'blob'});
  downloadBlob(blob,'recovered.p12'); password.value='';code.value='';ElMessage.success('证书已下载，请导入后登录聊天');
}
async function decide(id:number,approve:boolean){
  const res=await api.post<{code:string|null}>('/api/recovery/review/'+id,{approve,reason:notes[id]});
  if(res.code)issuedCode.value='#'+id+' · '+res.code;
}
onMounted(()=>{void refresh();timer=window.setInterval(()=>{if(!busy.value && !document.hidden)void refresh();},10000);});
onUnmounted(()=>window.clearInterval(timer));
</script>
<style scoped>
.recovery{max-width:780px;margin:32px auto;padding:0 20px;color:#203749}.el-card,form,.el-alert,.el-table{margin:16px 0}.el-input{margin:8px 0}.recovery p{line-height:1.7}
</style>
